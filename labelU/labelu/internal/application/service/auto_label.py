import asyncio
import json
import time
import uuid
from contextlib import ExitStack, contextmanager
from tempfile import TemporaryFile
from typing import Any

import httpx
from fastapi import status
from loguru import logger
from sqlalchemy.orm import Session

from labelu.internal.application.service.access import assert_task_access
from labelu.internal.adapter.persistence import crud_pre_annotation, crud_sample, crud_task
from labelu.internal.adapter.persistence import crud_auto_label_job, crud_yolo_model
from labelu.internal.application.service.model_validation import VALID_WEIGHT_FORMATS
from labelu.internal.application.command.auto_label import AutoLabelCommand, BatchAutoLabelCommand
from labelu.internal.application.response.auto_label import AutoLabelResponse, AutoLabelJobResponse
from labelu.internal.common.db import begin_transaction
from labelu.internal.common.error_code import ErrorCode, LabelUException
from labelu.internal.common.storage import get_model_read_url, get_storage_backend
from labelu.internal.common.config import settings
from labelu.internal.domain.models.auto_label_job import AutoLabelStatus
from labelu.internal.domain.models.pre_annotation import TaskPreAnnotation
from labelu.internal.domain.models.task import MediaType
from labelu.internal.domain.models.user import User


SUPPORTED_IMAGE_TOOLS = {"rectTool", "polygonTool", "pointTool", "lineTool"}


def _parse_task_config(raw_config: str | dict | None) -> dict[str, Any]:
    if not raw_config:
        return {}
    if isinstance(raw_config, dict):
        return raw_config
    try:
        return json.loads(raw_config)
    except json.JSONDecodeError:
        logger.warning("failed to parse task config: {}", raw_config)
        return {}


def _extract_tool_configs(task_config: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    labels: list[dict[str, Any]] = []
    config_by_tool: dict[str, Any] = {}
    for tool in task_config.get("tools", []) or []:
        tool_name = tool.get("tool")
        tool_config = tool.get("config", {}) or {}
        if tool_name not in SUPPORTED_IMAGE_TOOLS:
            continue
        attributes = tool_config.get("attributes", []) or []
        if not attributes:
            continue
        config_by_tool[tool_name] = tool_config
        for attr in attributes:
            labels.append(
                {
                    "name": attr.get("value") or attr.get("key"),
                    "display_name": attr.get("key"),
                    "color": attr.get("color"),
                    "tool": tool_name,
                }
            )
    return labels, config_by_tool


def _get_image_url(attachment) -> str:
    """Get a readable URL for the image, handling both local/global-S3 and external data source attachments."""
    if getattr(attachment, "data_source_id", None) and getattr(attachment, "data_source", None):
        from labelu.internal.application.service.datasource import get_presigned_url
        return get_presigned_url(attachment.data_source, attachment.path)
    return get_model_read_url(attachment.path)


def _build_model_payload(sample, task, task_config: dict[str, Any], cmd: AutoLabelCommand) -> dict[str, Any]:
    labels, config_by_tool = _extract_tool_configs(task_config)
    if not labels:
        raise LabelUException(
            code=ErrorCode.CODE_56002_AUTO_LABEL_NO_LABELS_CONFIGURED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return {
        "request_id": str(uuid.uuid4()),
        "image_url": _get_image_url(sample.file),
        "task": {
            "id": task.id,
            "name": task.name,
        },
        "labels": labels,
        "constraints": {
            "allowed_tools": list(config_by_tool.keys()),
            "max_results_per_label": 100,
            "filter_by_labels": cmd.filter_by_labels,
        },
        "prompt": cmd.prompt,
    }


def _annotation_meta(data: str | dict | None) -> dict[str, Any]:
    if not data:
        return {}
    parsed = data if isinstance(data, dict) else json.loads(data)
    return parsed.get("meta", {}) or {}


def _is_ai_generated(pre_annotation: TaskPreAnnotation) -> bool:
    # A re-imported JSONL may retain AI metadata, but belongs to its source file.
    if pre_annotation.file_id is not None:
        return False
    try:
        return _annotation_meta(pre_annotation.data).get("source_type") == "ai_generated"
    except Exception:
        return False


def _normalize_single_result(tool_name: str, item: dict[str, Any], order: int) -> dict[str, Any]:
    result_payload = item.get("result", item)
    attributes = item.get("attributes") or {}
    if item.get("score") is not None:
        attributes = {**attributes, "score": str(item["score"])}

    base = {
        "id": item.get("id") or str(uuid.uuid4()),
        "order": item.get("order", order),
        "label": item.get("label"),
        "visible": item.get("visible", True),
    }
    if attributes:
        base["attributes"] = attributes

    if tool_name == "rectTool":
        return {
            **base,
            "x": result_payload["x"],
            "y": result_payload["y"],
            "width": result_payload["width"],
            "height": result_payload["height"],
        }

    if tool_name == "polygonTool":
        return {
            **base,
            "type": result_payload.get("type", "line"),
            "points": result_payload.get("points") or result_payload.get("pointList") or [],
        }

    if tool_name == "lineTool":
        return {
            **base,
            "type": result_payload.get("type", "line"),
            "points": result_payload.get("points") or result_payload.get("pointList") or [],
        }

    if tool_name == "pointTool":
        return {
            **base,
            "x": result_payload["x"],
            "y": result_payload["y"],
        }

    raise LabelUException(
        code=ErrorCode.CODE_56005_AUTO_LABEL_INVALID_RESPONSE,
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def _normalize_results(model_data: dict[str, Any], sample_name: str, task_config: dict[str, Any]) -> dict[str, Any]:
    results = model_data.get("results", [])
    flattened: list[tuple[str, dict[str, Any]]] = []
    if isinstance(results, dict):
        for tool_name, items in results.items():
            for item in items or []:
                flattened.append((tool_name, item))
    else:
        for item in results:
            flattened.append((item.get("toolName"), item))

    grouped_annotations: dict[str, dict[str, Any]] = {}
    for index, (tool_name, item) in enumerate(flattened):
        if tool_name not in SUPPORTED_IMAGE_TOOLS:
            continue
        grouped_annotations.setdefault(tool_name, {"toolName": tool_name, "result": []})
        grouped_annotations[tool_name]["result"].append(_normalize_single_result(tool_name, item, index))

    _, config_by_tool = _extract_tool_configs(task_config)
    # Pre-annotation config format: { toolName: [{key, value, color}, ...] }
    pre_annotation_config = {
        tool_name: tool_cfg.get("attributes", [])
        for tool_name, tool_cfg in config_by_tool.items()
    }
    return {
        "sample_name": sample_name,
        "annotations": grouped_annotations,
        "config": pre_annotation_config,
        "meta": {
            "source_type": "ai_generated",
            "provider": settings.AI_PROVIDER,
            "model": model_data.get("model") or settings.AI_MODEL_NAME,
            "latency_ms": model_data.get("latency_ms"),
            "warning_message": model_data.get("warning_message"),
        },
    }


async def create(
    db: Session,
    task_id: int,
    sample_id: int,
    cmd: AutoLabelCommand,
    current_user: User,
) -> AutoLabelResponse:
    if not settings.AI_AUTO_LABEL_ENABLED:
        raise LabelUException(
            code=ErrorCode.CODE_56000_AUTO_LABEL_DISABLED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if not settings.AI_MODEL_ENDPOINT:
        logger.error("AI_MODEL_ENDPOINT is not configured")
        raise LabelUException(
            code=ErrorCode.CODE_56004_AUTO_LABEL_NOT_CONFIGURED,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    task = crud_task.get(db=db, task_id=task_id)
    if not task:
        raise LabelUException(
            code=ErrorCode.CODE_50002_TASK_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )

    collaborator_ids = {c.id for c in task.collaborators}
    if task.created_by != current_user.id and current_user.id not in collaborator_ids:
        raise LabelUException(
            code=ErrorCode.CODE_30001_NO_PERMISSION,
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if task.media_type != MediaType.IMAGE.value:
        raise LabelUException(
            code=ErrorCode.CODE_56001_AUTO_LABEL_UNSUPPORTED_MEDIA,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    sample = crud_sample.get(db=db, sample_id=sample_id)
    if not sample or sample.task_id != task_id or not sample.file:
        raise LabelUException(
            code=ErrorCode.CODE_55001_SAMPLE_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )

    existing_pre_annotations, _ = crud_pre_annotation.list_by(
        db=db,
        task_id=task_id,
        sample_name=sample.file.filename,
        page=0,
        size=100,
    )
    existing_ai_annotations = [item for item in existing_pre_annotations if _is_ai_generated(item)]
    if existing_ai_annotations and not cmd.overwrite:
        latest_pre_annotation = existing_ai_annotations[-1]
        meta = _annotation_meta(latest_pre_annotation.data)
        return AutoLabelResponse(
            status="COMPLETED",
            task_id=task_id,
            sample_id=sample_id,
            media_type=task.media_type,
            provider=meta.get("provider") or settings.AI_PROVIDER,
            model=meta.get("model") or settings.AI_MODEL_NAME,
            latency_ms=meta.get("latency_ms"),
            pre_annotation_id=latest_pre_annotation.id,
            warning_message=meta.get("warning_message"),
        )

    model_payload = _build_model_payload(sample, task, _parse_task_config(task.config), cmd)
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=settings.AI_MODEL_TIMEOUT_SECONDS) as client:
            response = await client.post(settings.AI_MODEL_ENDPOINT, json=model_payload)
            if response.status_code >= 400:
                logger.error(
                    "model service returned {}: {}",
                    response.status_code,
                    response.text,
                )
            response.raise_for_status()
            model_data = response.json()
    except Exception as exc:
        logger.opt(exception=exc).error("auto label model request failed")
        detail = response.text if 'response' in dir() and hasattr(response, 'text') else str(exc)
        raise LabelUException(
            code=ErrorCode.CODE_56003_AUTO_LABEL_MODEL_ERROR,
            message=detail,
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    normalized_payload = _normalize_results(
        model_data=model_data,
        sample_name=sample.file.filename,
        task_config=_parse_task_config(task.config),
    )
    normalized_payload["meta"]["latency_ms"] = int((time.perf_counter() - start) * 1000)

    with begin_transaction(db):
        if existing_ai_annotations:
            crud_pre_annotation.delete(
                db=db,
                pre_annotation_ids=[item.id for item in existing_ai_annotations],
            )

        pre_annotations = crud_pre_annotation.batch(
            db=db,
            pre_annotations=[
                TaskPreAnnotation(
                    task_id=task_id,
                    file_id=None,
                    sample_name=sample.file.filename,
                    data=json.dumps(normalized_payload, ensure_ascii=False),
                    created_by=current_user.id,
                    updated_by=current_user.id,
                )
            ],
        )

    created_pre_annotation = pre_annotations[0]
    meta = normalized_payload.get("meta", {})
    return AutoLabelResponse(
        status="COMPLETED",
        task_id=task_id,
        sample_id=sample_id,
        media_type=task.media_type,
        provider=meta.get("provider") or settings.AI_PROVIDER,
        model=meta.get("model") or settings.AI_MODEL_NAME,
        latency_ms=meta.get("latency_ms"),
        pre_annotation_id=created_pre_annotation.id,
        warning_message=meta.get("warning_message"),
    )


# ── Batch auto-label ──────────────────────────────────────────────────────────


async def create_batch_job(
    db: Session,
    task_id: int,
    cmd: BatchAutoLabelCommand,
    current_user: User,
) -> AutoLabelJobResponse:
    if not settings.AI_AUTO_LABEL_ENABLED:
        raise LabelUException(
            code=ErrorCode.CODE_56000_AUTO_LABEL_DISABLED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    task = crud_task.get(db=db, task_id=task_id)
    if not task:
        raise LabelUException(
            code=ErrorCode.CODE_50002_TASK_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )

    assert_task_access(task, current_user)

    video = task.media_type == MediaType.VIDEO.value
    if not video and task.media_type != MediaType.IMAGE.value:
        raise LabelUException(
            code=ErrorCode.CODE_56001_AUTO_LABEL_UNSUPPORTED_MEDIA,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if not (settings.YOLO_TRAIN_ENDPOINT if video else settings.AI_MODEL_ENDPOINT):
        raise LabelUException(
            code=ErrorCode.CODE_56004_AUTO_LABEL_NOT_CONFIGURED,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    if cmd.model_id is not None:
        model = crud_yolo_model.get(db, cmd.model_id)
        if not model:
            raise LabelUException(
                code=ErrorCode.CODE_57000_YOLO_MODEL_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not video or cmd.detector != "yolo" or model.format.lower() not in VALID_WEIGHT_FORMATS:
            raise LabelUException(
                code=ErrorCode.CODE_57001_YOLO_MODEL_INVALID_FORMAT,
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    if video:
        has_labels = cmd.detector == "yolo" or any(s.strip() for s in cmd.labels.split(","))
    else:
        has_labels = bool(_extract_tool_configs(_parse_task_config(task.config))[0])
    if not has_labels:
        raise LabelUException(
            code=ErrorCode.CODE_56002_AUTO_LABEL_NO_LABELS_CONFIGURED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if cmd.sample_id is not None:
        sample = crud_sample.get(db=db, sample_id=cmd.sample_id)
        if not video or not sample or sample.task_id != task_id or sample.deleted_at:
            raise LabelUException(
                code=ErrorCode.CODE_55001_SAMPLE_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        new_samples = [sample]
    else:
        new_samples = crud_sample.list_new_samples(db=db, task_id=task_id)
    if not new_samples:
        raise LabelUException(
            code=ErrorCode.CODE_56006_AUTO_LABEL_NO_SAMPLES,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    sample_ids = [s.id for s in new_samples]

    with begin_transaction(db):
        job = crud_auto_label_job.create(
            db=db,
            task_id=task_id,
            user_id=current_user.id,
            sample_count=len(sample_ids),
            filter_by_labels=cmd.filter_by_labels,
        )
        job_id = job.id

    asyncio.get_event_loop().run_in_executor(
        None, _run_batch_auto_label_sync, job_id, task_id, sample_ids, cmd
    )

    return AutoLabelJobResponse(
        id=job_id,
        task_id=task_id,
        status=AutoLabelStatus.PENDING.value,
        sample_count=len(sample_ids),
        processed_count=0,
        success_count=0,
        failed_count=0,
        created_at=job.created_at,
    )


def get_batch_job(db: Session, task_id: int, job_id: int, current_user: User) -> AutoLabelJobResponse:
    job = crud_auto_label_job.get(db=db, job_id=job_id)
    task = crud_task.get(db=db, task_id=task_id)
    if not task or not job or job.task_id != task_id:
        raise LabelUException(
            code=ErrorCode.CODE_50002_TASK_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    assert_task_access(task, current_user)
    return AutoLabelJobResponse(
        id=job.id,
        task_id=job.task_id,
        status=job.status,
        sample_count=job.sample_count or 0,
        processed_count=job.processed_count or 0,
        success_count=job.success_count or 0,
        failed_count=job.failed_count or 0,
        error_message=job.error_message,
        created_at=job.created_at,
    )


def _run_batch_auto_label_sync(job_id: int, task_id: int, sample_ids: list[int], cmd: BatchAutoLabelCommand):
    """Run batch auto-label in a thread. Processes samples sequentially."""
    from labelu.internal.common.db import SessionLocal

    db = SessionLocal()
    try:
        job = crud_auto_label_job.get(db=db, job_id=job_id)
        with begin_transaction(db):
            crud_auto_label_job.update_status(db, job, AutoLabelStatus.PROCESSING.value)

        task = crud_task.get(db=db, task_id=task_id)
        task_config = _parse_task_config(task.config)
        video = task.media_type == MediaType.VIDEO.value

        for sample_id in sample_ids:
            try:
                _process_single_sample(db, task, task_config, sample_id, cmd, job)
                with begin_transaction(db):
                    crud_auto_label_job.increment_progress(db, job, success=True)
            except Exception as exc:
                logger.error("Batch auto-label failed for sample {}: {}", sample_id, str(exc))
                with begin_transaction(db):
                    if video:
                        job.error_message = str(exc) if isinstance(exc, VideoLabelError) else "Video processing failed"
                    crud_auto_label_job.increment_progress(db, job, success=False)

        with begin_transaction(db):
            failed = video and job.failed_count == len(sample_ids)
            crud_auto_label_job.update_status(
                db, job, AutoLabelStatus.FAILED.value if failed else AutoLabelStatus.COMPLETED.value
            )
    except Exception as e:
        logger.error("Batch auto-label job {} failed: {}", job_id, str(e))
        try:
            job = crud_auto_label_job.get(db=db, job_id=job_id)
            with begin_transaction(db):
                crud_auto_label_job.update_status(
                    db, job, AutoLabelStatus.FAILED.value,
                    error_message=str(e),
                )
        except Exception:
            logger.error("Failed to update auto-label job status for job {}", job_id)
    finally:
        db.close()


class VideoLabelError(Exception):
    pass


@contextmanager
def _media_stream(path, url):
    if path is not None:
        with path.open("rb") as stream:
            yield stream
        return
    with TemporaryFile() as stream:
        with httpx.stream("GET", url, timeout=120) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                stream.write(chunk)
        stream.seek(0)
        yield stream


def _video_prediction(db, attachment, cmd):
    name = attachment.filename
    storage = get_storage_backend()
    path = None if attachment.data_source_id else storage.get_local_path(attachment.path)
    url = _get_image_url(attachment) if path is None else None
    if cmd.model_id is not None:
        model = crud_yolo_model.get(db, cmd.model_id)
        if not model or model.format.lower() not in VALID_WEIGHT_FORMATS:
            raise VideoLabelError("Selected YOLO model is no longer available")
        suffix = model.format.lower()
        model_path = storage.get_local_path(model.path)
        model_url = storage.get_read_url(model.path) if model_path is None else None
    # Do not hold a database connection during video inference.
    db.rollback()
    with ExitStack() as stack:
        stream = stack.enter_context(_media_stream(path, url))
        files = {"video": ("input.mp4", stream, "application/octet-stream")}
        if cmd.model_id is not None:
            weights = stack.enter_context(_media_stream(model_path, model_url))
            files["weights"] = (f"model{suffix}", weights, "application/octet-stream")
        response = httpx.post(
            settings.YOLO_TRAIN_ENDPOINT.rstrip("/") + "/track-video",
            data={"detector": cmd.detector, "stride": str(cmd.stride), "labels": cmd.labels},
            files=files,
            timeout=httpx.Timeout(7200, connect=10),
        )
    if response.status_code == 422:
        detail = response.json().get("detail")
        raise VideoLabelError(detail if isinstance(detail, str) else "Invalid video parameters")
    response.raise_for_status()
    tool = response.json()
    if cmd.model_id is not None:
        if not tool.pop("custom_weights", False):
            raise VideoLabelError("Update the tracking service to enable library models")
        tool["model_id"] = cmd.model_id
    if not tool["result"]:
        raise VideoLabelError("No objects detected")
    return {
        "sample_name": name,
        "annotations": {"videoObjectTool": {"toolName": "videoObjectTool", **tool}},
        "meta": {"source_type": "ai_generated", "model": cmd.detector, "tracker": "bytetrack"},
    }


def _process_single_sample(
    db: Session,
    task,
    task_config: dict[str, Any],
    sample_id: int,
    cmd: BatchAutoLabelCommand,
    job,
):
    """Process a single sample: call model, normalize results, save pre-annotation."""
    sample = crud_sample.get(db=db, sample_id=sample_id)
    if not sample or sample.task_id != task.id or not sample.file:
        raise ValueError(f"Sample {sample_id} not found or has no file")

    if task.media_type == MediaType.VIDEO.value:
        normalized_payload = _video_prediction(db, sample.file, cmd)
    else:
        normalized_payload = _image_prediction(sample, task, task_config, cmd.filter_by_labels)
    _save_prediction(db, task, sample, job, normalized_payload)


def _image_prediction(sample, task, task_config, filter_by_labels):
    # Build payload
    labels, config_by_tool = _extract_tool_configs(task_config)
    payload = {
        "request_id": str(uuid.uuid4()),
        "image_url": _get_image_url(sample.file),
        "task": {"id": task.id, "name": task.name},
        "labels": labels,
        "constraints": {
            "allowed_tools": list(config_by_tool.keys()),
            "max_results_per_label": 100,
            "filter_by_labels": filter_by_labels,
        },
        "prompt": None,
    }

    # Synchronous HTTP call (we're in a thread)
    with httpx.Client(timeout=settings.AI_MODEL_TIMEOUT_SECONDS) as client:
        response = client.post(settings.AI_MODEL_ENDPOINT, json=payload)
        if response.status_code >= 400:
            logger.error("model service returned {}: {}", response.status_code, response.text)
        response.raise_for_status()
        model_data = response.json()

    return _normalize_results(
        model_data=model_data,
        sample_name=sample.file.filename,
        task_config=task_config,
    )


def _merge_video_labels(task, tracks):
    """Reuse configured IDs and add only classes present in the prediction."""
    config = json.loads(task.config) if task.config else {}
    tools = config.setdefault("tools", [])
    targets = [
        tool for name in ("videoSegmentTool", "videoFrameTool")
        for tool in tools if tool.get("tool") == name
    ]
    if not targets:
        targets.append({"tool": "videoSegmentTool", "config": {"attributes": []}})
        tools.append(targets[0])
    attributes = targets[0].setdefault("config", {}).setdefault("attributes", [])
    known = list(config.get("attributes") or [])
    for tool in targets:
        known.extend(tool["config"].get("attributes") or [])
    by_name = {}
    for field in ("value", "key"):
        for item in known:
            if item.get(field) and item.get("value"):
                by_name.setdefault(item[field].strip().casefold(), item["value"])
    colors = ("#1677ff", "#13c2c2", "#722ed1", "#eb2f96", "#52c41a", "#fa8c16")
    added = False
    for track in tracks:
        label = track["label"].strip()
        if not label:
            raise VideoLabelError("Empty YOLO class name")
        key = label.casefold()
        if key not in by_name:
            attributes.append({"key": label, "value": label, "color": colors[len(attributes) % len(colors)]})
            by_name[key] = label
            added = True
        track["label"] = by_name[key]
    if added:
        task.config = json.dumps(config, ensure_ascii=False)


def _save_prediction(db, task, sample, job, normalized_payload):
    task_id = task.id
    filename = sample.file.filename
    video_tool = normalized_payload["annotations"].get("videoObjectTool")

    with begin_transaction(db):
        if video_tool and normalized_payload["meta"]["model"] == "yolo":
            # Serialize config merges by task, without holding the lock during inference.
            task = crud_task.get(db, task_id, lock=True)
            if not task:
                raise VideoLabelError("Task is no longer available")
            _merge_video_labels(task, video_tool["result"])
        existing_pre_annotations, _ = crud_pre_annotation.list_by(
            db=db, task_id=task_id, sample_name=filename, page=0, size=100,
        )
        existing_ai = [item for item in existing_pre_annotations if _is_ai_generated(item)]
        if existing_ai:
            crud_pre_annotation.delete(db=db, pre_annotation_ids=[item.id for item in existing_ai])

        crud_pre_annotation.batch(
            db=db,
            pre_annotations=[
                TaskPreAnnotation(
                    task_id=task_id,
                    file_id=None,
                    sample_name=filename,
                    data=json.dumps(normalized_payload, ensure_ascii=False),
                    created_by=job.created_by,
                    updated_by=job.created_by,
                )
            ],
        )
