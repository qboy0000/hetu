import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

import aiofiles
from fastapi import status
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from labelu.internal.application.command.yolo_model import UpdateYoloModelCommand, UploadYoloModelCommand
from labelu.internal.application.response.yolo_model import YoloModelResponse
from labelu.internal.adapter.persistence import crud_yolo_model
from labelu.internal.application.service.access import assert_owner
from labelu.internal.common.config import settings
from labelu.internal.common.db import begin_transaction
from labelu.internal.common.error_code import ErrorCode, LabelUException
from labelu.internal.common.storage import get_storage_backend
from labelu.internal.domain.models.user import User
from labelu.internal.domain.models.yolo_model import YoloModel

CHUNK_SIZE = 8 * 1024 * 1024  # 8MB


def _allowed_formats() -> set:
    return {
        ext.strip().lower()
        for ext in settings.YOLO_MODEL_FORMATS.split(",")
        if ext.strip()
    }


def _validate_format(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    allowed = _allowed_formats()
    if not suffix or suffix not in allowed:
        raise LabelUException(
            code=ErrorCode.CODE_57001_YOLO_MODEL_INVALID_FORMAT,
            message=f"Unsupported model format '{suffix}', allowed: {sorted(allowed)}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return suffix


def _sanitize_filename(filename: str) -> str:
    base = filename.split("/")[-1].split("\\")[-1]
    sanitized = re.sub(r"%", "_pct_", base)
    return re.sub(r'[\\/*?:"<>|#]', "_", sanitized)


def _build_storage_path(filename: str) -> str:
    """Unique key under the configured model directory to avoid name clashes."""
    safe_name = _sanitize_filename(filename)
    prefix = uuid.uuid4().hex[:12]
    return f"{settings.YOLO_MODEL_DIR.strip('/')}/{prefix}-{safe_name}"


def _to_response(model: YoloModel) -> YoloModelResponse:
    storage = get_storage_backend()
    if storage.is_remote:
        url = storage.get_read_url(model.path)
    else:
        url = f"{settings.API_V1_STR}/models/{model.id}/download"
    return YoloModelResponse(
        id=model.id,
        name=model.name,
        filename=model.filename,
        format=model.format,
        size=model.size,
        description=model.description,
        url=url,
        storage_backend=storage.backend_name,
        created_by=model.created_by,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _get_model_or_404(db: Session, model_id: int) -> YoloModel:
    model = crud_yolo_model.get(db=db, model_id=model_id)
    if not model:
        raise LabelUException(
            code=ErrorCode.CODE_57000_YOLO_MODEL_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return model


async def create(
    db: Session, cmd: UploadYoloModelCommand, current_user: User
) -> YoloModelResponse:
    original_filename = cmd.file.filename or ""
    if not original_filename:
        raise LabelUException(
            code=ErrorCode.CODE_57001_YOLO_MODEL_INVALID_FORMAT,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    file_format = _validate_format(original_filename)
    safe_name = _sanitize_filename(original_filename)
    display_name = (cmd.name or "").strip() or safe_name
    storage_path = _build_storage_path(original_filename)
    storage = get_storage_backend()

    temp_file_path: Optional[Path] = None
    total_size = 0
    try:
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            temp_file_path = Path(temp_file.name)

        async with aiofiles.open(temp_file_path, "wb") as out_file:
            while True:
                chunk = await cmd.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > settings.YOLO_MODEL_MAX_SIZE:
                    raise LabelUException(
                        code=ErrorCode.CODE_57002_YOLO_MODEL_TOO_LARGE,
                        message=(
                            f"Model file exceeds {settings.YOLO_MODEL_MAX_SIZE} bytes limit"
                        ),
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    )
                await out_file.write(chunk)

        storage.save_file(
            local_path=temp_file_path,
            key=storage_path,
            content_type=cmd.file.content_type,
        )
    except LabelUException:
        raise
    except Exception as exc:
        logger.opt(exception=exc).error("upload yolo model failed")
        raise LabelUException(
            code=ErrorCode.CODE_57003_YOLO_MODEL_UPLOAD_ERROR,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    finally:
        if temp_file_path and temp_file_path.exists():
            os.remove(temp_file_path)

    if not storage.exists(storage_path):
        logger.error("saved yolo model not found: {}", storage_path)
        raise LabelUException(
            code=ErrorCode.CODE_57003_YOLO_MODEL_UPLOAD_ERROR,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    with begin_transaction(db):
        model = crud_yolo_model.create(
            db=db,
            model=YoloModel(
                name=display_name,
                filename=safe_name,
                path=storage_path,
                size=total_size,
                format=file_format,
                description=cmd.description,
                created_by=current_user.id,
                updated_by=current_user.id,
            ),
        )

    logger.info(
        "YOLO model uploaded: id={}, path={}, size={} bytes",
        model.id,
        storage_path,
        total_size,
    )
    return _to_response(model)


async def list_all(
    db: Session, page: int = 0, size: int = 100
) -> Tuple[List[YoloModelResponse], int]:
    models, total = crud_yolo_model.list_all(db=db, page=page, size=size)
    return [_to_response(model) for model in models], total


def get(db: Session, model_id: int) -> YoloModelResponse:
    return _to_response(_get_model_or_404(db=db, model_id=model_id))


def update(
    db: Session, model_id: int, cmd: UpdateYoloModelCommand, current_user: User
) -> YoloModelResponse:
    """Update metadata of a model. Only the uploader may edit it."""
    model = _get_model_or_404(db=db, model_id=model_id)
    assert_owner(model, current_user)

    with begin_transaction(db):
        # An explicit null clears the description; a blank name is ignored
        # because the column is NOT NULL.
        if cmd.name is not None and cmd.name.strip():
            model.name = cmd.name.strip()
        if "description" in cmd.model_fields_set:
            model.description = cmd.description
            if cmd.description is None:
                # SQLAlchemy does not emit an UPDATE for a None assignment
                flag_modified(model, "description")
        model.updated_by = current_user.id
        db.flush()
        db.refresh(model)

    logger.info("YOLO model updated: id={}, by={}", model.id, current_user.id)
    return _to_response(model)


async def download(db: Session, model_id: int) -> dict:
    """Return either a local path or a presigned redirect URL for the model file."""
    model = _get_model_or_404(db=db, model_id=model_id)
    storage = get_storage_backend()
    if storage.is_remote:
        return {"redirect_url": storage.get_read_url(model.path)}
    local_path = storage.get_local_path(model.path)
    if not local_path or not local_path.exists():
        raise LabelUException(
            code=ErrorCode.CODE_57000_YOLO_MODEL_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return {"local_path": str(local_path), "filename": model.filename}


async def delete(db: Session, model_id: int, current_user: User) -> None:
    model = _get_model_or_404(db=db, model_id=model_id)
    assert_owner(model, current_user)

    storage = get_storage_backend()
    try:
        if storage.exists(model.path):
            storage.delete(model.path)
    except Exception as exc:
        # DB record is still soft-deleted; an orphaned file is preferable to a
        # model that cannot be deleted at all.
        logger.error("failed to delete model file {}: {}", model.path, exc)

    with begin_transaction(db):
        crud_yolo_model.soft_delete(db=db, db_obj=model)
