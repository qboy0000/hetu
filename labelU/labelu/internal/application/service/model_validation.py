"""Validate a library model by running it on a single uploaded image.

Inference is done by the yolo-train service, which already ships ultralytics;
the backend only proxies the image and the weights and shapes the response.
"""
from pathlib import Path

import httpx
from fastapi import UploadFile, status
from loguru import logger
from sqlalchemy.orm import Session

from labelu.internal.adapter.persistence import crud_yolo_model
from labelu.internal.application.response.model_validation import ModelDetection, ModelValidationResponse
from labelu.internal.common.config import settings
from labelu.internal.common.error_code import ErrorCode, LabelUException
from labelu.internal.common.storage import get_storage_backend
from labelu.internal.domain.models.user import User

MAX_IMAGE_BYTES = 20 * 1024 * 1024
VALID_WEIGHT_FORMATS = {".pt", ".onnx"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def _ensure_available() -> None:
    if not settings.YOLO_TRAIN_ENABLED:
        raise LabelUException(
            code=ErrorCode.CODE_58010_VALIDATION_DISABLED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not settings.YOLO_TRAIN_ENDPOINT:
        raise LabelUException(
            code=ErrorCode.CODE_58011_VALIDATION_NOT_CONFIGURED,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def _weights(model) -> bytes:
    storage = get_storage_backend()
    local_path = storage.get_local_path(model.path)
    if local_path and Path(local_path).exists():
        return Path(local_path).read_bytes()
    response = httpx.get(
        storage.get_read_url(model.path),
        timeout=settings.YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.content


async def predict(
    db: Session,
    model_id: int,
    image: UploadFile,
    conf: float,
    current_user: User,
) -> ModelValidationResponse:
    _ensure_available()
    model = crud_yolo_model.get(db=db, model_id=model_id)
    if not model:
        raise LabelUException(
            code=ErrorCode.CODE_57000_YOLO_MODEL_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if (model.format or "").lower() not in VALID_WEIGHT_FORMATS:
        raise LabelUException(
            code=ErrorCode.CODE_58012_VALIDATION_UNSUPPORTED_FORMAT,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    suffix = Path(image.filename or "").suffix.lower()
    if suffix not in IMAGE_SUFFIXES:
        raise LabelUException(
            code=ErrorCode.CODE_58014_VALIDATION_INVALID_IMAGE,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    image_bytes = await image.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise LabelUException(
            code=ErrorCode.CODE_58014_VALIDATION_INVALID_IMAGE,
            message="Image exceeds the 20MB limit",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        weights_bytes = _weights(model)
    except Exception as exc:
        logger.opt(exception=exc).error("could not read validation weights of model {}", model_id)
        raise LabelUException(
            code=ErrorCode.CODE_58013_VALIDATION_SERVICE_ERROR,
            message="Could not read the model file",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    endpoint = f"{settings.YOLO_TRAIN_ENDPOINT.rstrip('/')}/predict"
    response = None
    try:
        async with httpx.AsyncClient(timeout=settings.YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS) as client:
            response = await client.post(
                endpoint,
                files={
                    "image": (image.filename, image_bytes, image.content_type or "application/octet-stream"),
                    "weights": (model.filename or "model.pt", weights_bytes, "application/octet-stream"),
                },
                data={"conf": conf},
            )
            if response.status_code >= 400:
                logger.error("validation service returned {}: {}", response.status_code, response.text)
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        logger.opt(exception=exc).error("validation service request failed")
        detail = response.text if response is not None else str(exc)
        raise LabelUException(
            code=ErrorCode.CODE_58013_VALIDATION_SERVICE_ERROR,
            message=detail[:500],
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    return ModelValidationResponse(
        model_id=model_id,
        model=model.name or model.filename or "",
        width=int(payload.get("width") or 0),
        height=int(payload.get("height") or 0),
        conf=float(payload.get("conf") or conf),
        task=payload.get("task") or "detect",
        elapsed_ms=int(payload.get("elapsed_ms") or 0),
        detections=[ModelDetection(**item) for item in payload.get("detections") or []],
    )
