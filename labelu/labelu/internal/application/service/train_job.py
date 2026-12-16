import asyncio
import math
import os
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, List, Optional

import httpx
from fastapi import status
from loguru import logger
from sqlalchemy.orm import Session

from labelu.internal.application.command.train_job import CreateTrainJobCommand
from labelu.internal.application.response.train_job import TrainJobResponse
from labelu.internal.adapter.persistence import crud_task
from labelu.internal.adapter.persistence import crud_train_job
from labelu.internal.adapter.persistence import crud_yolo_model
from labelu.internal.application.service.access import assert_task_access
from labelu.internal.application.service.yolo_model import _build_storage_path, _sanitize_filename
from labelu.internal.common import yolo_dataset
from labelu.internal.common.config import settings
from labelu.internal.common.db import SessionLocal, begin_transaction
from labelu.internal.common.error_code import ErrorCode, LabelUException
from labelu.internal.common.storage import get_storage_backend
from labelu.internal.domain.models.task import MediaType
from labelu.internal.domain.models.train_job import ACTIVE_STATUSES, TrainJob, TrainJobStatus
from labelu.internal.domain.models.user import User
from labelu.internal.domain.models.yolo_model import YoloModel

# Number of consecutive failed status calls (each after a poll interval) before
# a job is given up on, so a short blip of the training service does not fail it.
MAX_POLL_FAILURES = 30
_LOG_TAIL_LINES = 200
# Suffix of jobs that were started automatically, instead of by a user.
AUTO_JOB_SUFFIX = "-auto"


# ── helpers ──────────────────────────────────────────────────────────────────


def _client(timeout: Optional[float] = None) -> httpx.Client:
    return httpx.Client(
        base_url=settings.YOLO_TRAIN_ENDPOINT.rstrip("/"),
        timeout=timeout or settings.YOLO_TRAIN_TIMEOUT_SECONDS,
    )


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _json_safe(value: Any) -> Any:
    """Replace NaN/inf with None: they are not valid JSON and break JSON.parse."""
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _local_time(value: Any) -> Optional[datetime]:
    """A timestamp from the training service, as a naive local time like the other columns."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _to_response(job: TrainJob, task_name: Optional[str] = None, include_log: bool = True) -> TrainJobResponse:
    params = crud_train_job.parse_json(job.params, {}) or {}
    elapsed = None
    if job.started_at:
        end = job.finished_at or (datetime.now() if job.status in ACTIVE_STATUSES else None)
        elapsed = round((end - job.started_at).total_seconds(), 1) if end else None
    return TrainJobResponse(
        id=job.id,
        task_id=job.task_id,
        task_name=task_name,
        name=job.name,
        base_model_id=job.base_model_id,
        task_mode=job.task_mode,
        status=job.status,
        params={k: v for k, v in params.items() if k != "classes"},
        classes=params.get("classes") or [],
        sample_count=job.sample_count or 0,
        train_count=job.train_count or 0,
        val_count=job.val_count or 0,
        epoch=job.epoch or 0,
        total_epochs=job.total_epochs or 0,
        progress=job.progress or 0,
        metrics=crud_train_job.parse_json(job.metrics, None),
        history=crud_train_job.parse_json(job.history, None),
        log_tail=job.log_tail if include_log else None,
        started_at=job.started_at,
        finished_at=job.finished_at,
        elapsed_seconds=elapsed,
        output_model_id=job.output_model_id,
        error_message=job.error_message,
        created_by=job.created_by,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def _get_job_or_404(db: Session, task_id: int, job_id: int) -> TrainJob:
    job = crud_train_job.get(db=db, job_id=job_id)
    if not job or job.task_id != task_id:
        raise LabelUException(
            code=ErrorCode.CODE_58005_TRAIN_JOB_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return job


def _ensure_available() -> None:
    if not settings.YOLO_TRAIN_ENABLED:
        raise LabelUException(
            code=ErrorCode.CODE_58000_TRAIN_DISABLED,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not settings.YOLO_TRAIN_ENDPOINT:
        logger.error("YOLO_TRAIN_ENDPOINT is not configured")
        raise LabelUException(
            code=ErrorCode.CODE_58001_TRAIN_NOT_CONFIGURED,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def _collect_samples(db: Session, task) -> tuple:
    """(usable samples, classes, task_mode) for a task; raises LabelUException when untrainable."""
    samples = crud_train_job.list_done_samples(db=db, task_id=task.id)
    classes, task_mode = yolo_dataset.resolve_mode(yolo_dataset.parse_json(task.config, {}), samples)
    usable = [
        sample
        for sample in samples
        if sample.file is not None and yolo_dataset.has_annotations(yolo_dataset.sample_result(sample))
    ]
    if len(usable) < settings.YOLO_TRAIN_MIN_SAMPLES:
        raise LabelUException(
            code=ErrorCode.CODE_58004_TRAIN_NO_SAMPLES,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return usable, classes, task_mode


def _materialize(storage, key: str, target_dir: Path) -> Path:
    """Copy a stored file into `target_dir` so it can be uploaded and cleaned up with it.

    The copy is deliberate: cleaning up must never touch the stored original.
    """
    target = target_dir / "base_model.bin"
    local_path = storage.get_local_path(key)
    if local_path and local_path.exists():
        shutil.copyfile(local_path, target)
        return target
    response = httpx.get(storage.get_read_url(key), timeout=settings.YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target


def _check_task_access(db: Session, task_id: int, current_user: User) -> None:
    task = crud_task.get(db=db, task_id=task_id)
    if not task:
        raise LabelUException(
            code=ErrorCode.CODE_50002_TASK_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    assert_task_access(task, current_user)


# ── API operations ───────────────────────────────────────────────────────────


def create(
    db: Session,
    task_id: int,
    cmd: CreateTrainJobCommand,
    current_user: User,
    auto: bool = False,
) -> TrainJobResponse:
    _ensure_available()

    task = crud_task.get(db=db, task_id=task_id)
    if not task:
        raise LabelUException(
            code=ErrorCode.CODE_50002_TASK_NOT_FOUND,
            status_code=status.HTTP_404_NOT_FOUND,
        )
    assert_task_access(task, current_user)

    if task.media_type != MediaType.IMAGE.value:
        raise LabelUException(
            code=ErrorCode.CODE_58002_TRAIN_UNSUPPORTED_MEDIA,
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    _, classes, task_mode = _collect_samples(db, task)

    base_model = None
    if cmd.base_model_id is not None:
        base_model = crud_yolo_model.get(db=db, model_id=cmd.base_model_id)
        if not base_model:
            raise LabelUException(
                code=ErrorCode.CODE_57000_YOLO_MODEL_NOT_FOUND,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        # Only PyTorch checkpoints carry the weights ultralytics can resume from.
        if base_model.format != ".pt":
            raise LabelUException(
                code=ErrorCode.CODE_58009_TRAIN_BASE_MODEL_INVALID,
                message="Base model must be a .pt file",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    if crud_train_job.get_active_by_task(db=db, task_id=task_id):
        raise LabelUException(
            code=ErrorCode.CODE_58006_TRAIN_JOB_RUNNING,
            status_code=status.HTTP_409_CONFLICT,
        )

    val_ratio = cmd.val_ratio if cmd.val_ratio is not None else settings.YOLO_TRAIN_VAL_RATIO
    params = {
        "model": cmd.model,
        "epochs": cmd.epochs,
        "imgsz": cmd.imgsz,
        "batch": cmd.batch,
        "device": cmd.device,
        "patience": cmd.patience,
        "val_ratio": val_ratio,
        "classes": classes,
    }
    if auto:
        # A job started by the system rather than from the "模型训练" panel.
        params["auto"] = True
    with begin_transaction(db):
        job = crud_train_job.create(
            db=db,
            job=TrainJob(
                task_id=task_id,
                name=(cmd.name or "").strip() or (f"{task.name}{AUTO_JOB_SUFFIX}" if auto else task.name),
                base_model_id=base_model.id if base_model else None,
                task_mode=task_mode,
                status=TrainJobStatus.PENDING.value,
                params=crud_train_job.dump_json(params),
                total_epochs=cmd.epochs,
                created_by=current_user.id,
            ),
        )

    logger.info("Training job {} created for task {} by user {}", job.id, task_id, current_user.id)
    asyncio.get_event_loop().run_in_executor(None, _run_job, job.id)
    return _to_response(job)


def auto_start_on_finish(db: Session, task_id: int, current_user: User) -> Optional[TrainJobResponse]:
    """Start training for a task that has just been fully annotated.

    Called when a task turns FINISHED. It never raises: saving the last
    annotation must not fail because training could not be started. The job
    shows up in the task's training list like any other one.
    """
    if not settings.YOLO_TRAIN_AUTO_ON_FINISH_ENABLED:
        return None
    if not settings.YOLO_TRAIN_ENABLED or not settings.YOLO_TRAIN_ENDPOINT:
        logger.warning("auto training is on but YOLO_TRAIN_ENABLED / YOLO_TRAIN_ENDPOINT is not set")
        return None
    try:
        # No user picks a starting point here, so take the newest .pt weights of
        # the model library. Without any, the official pretrained weights are used.
        base_model = crud_yolo_model.latest_pt(db)
        if base_model is None:
            logger.warning("auto training of task {}: the model library has no .pt model, using official weights", task_id)
        response = create(
            db=db,
            task_id=task_id,
            cmd=CreateTrainJobCommand(base_model_id=base_model.id if base_model else None),
            current_user=current_user,
            auto=True,
        )
    except LabelUException as exc:
        # Expected cases: no trainable samples, training disabled, a job is already running.
        logger.warning("auto training of task {} was not started: {}", task_id, exc.msg)
        return None
    except Exception as exc:
        logger.exception("auto training of task {} failed to start: {}", task_id, exc)
        return None
    logger.info("auto training job {} started for task {}", response.id, task_id)
    return response


def list_by_task(db: Session, task_id: int, current_user: User) -> List[TrainJobResponse]:
    _check_task_access(db, task_id, current_user)
    return [_to_response(job) for job in crud_train_job.list_by_task(db=db, task_id=task_id)]


def list_all(db: Session, current_user: User) -> List[TrainJobResponse]:
    """Training jobs of every task the user may access, newest first.

    The list leaves out the logs: they are fetched per job, so the list stays
    small even with many jobs.
    """
    return [
        _to_response(job, task_name=task_name, include_log=False)
        for job, task_name in crud_train_job.list_accessible(db, user_id=current_user.id)
    ]


def get(db: Session, task_id: int, job_id: int, current_user: User) -> TrainJobResponse:
    job = _get_job_or_404(db=db, task_id=task_id, job_id=job_id)
    _check_task_access(db, task_id, current_user)
    return _to_response(job)


def cancel(db: Session, task_id: int, job_id: int, current_user: User) -> TrainJobResponse:
    job = _get_job_or_404(db=db, task_id=task_id, job_id=job_id)
    _check_task_access(db, task_id, current_user)

    if job.status not in ACTIVE_STATUSES:
        raise LabelUException(
            code=ErrorCode.CODE_58008_TRAIN_JOB_NOT_CANCELLABLE,
            status_code=status.HTTP_409_CONFLICT,
        )

    if job.external_job_id:
        try:
            with _client() as client:
                response = client.delete(f"/train/{job.external_job_id}")
                # 404: the service no longer knows the job, nothing to stop.
                # 409: the service already finished it, so it is not cancellable.
                if response.status_code == status.HTTP_409_CONFLICT:
                    raise LabelUException(
                        code=ErrorCode.CODE_58008_TRAIN_JOB_NOT_CANCELLABLE,
                        status_code=status.HTTP_409_CONFLICT,
                    )
                if response.status_code != status.HTTP_404_NOT_FOUND:
                    response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LabelUException(
                code=ErrorCode.CODE_58007_TRAIN_SERVICE_ERROR,
                message=str(exc),
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

    job = crud_train_job.update_status(db, job.id, TrainJobStatus.CANCELLED.value, finished_at=datetime.now())
    logger.info("Training job {} cancelled by user {}", job_id, current_user.id)
    return _to_response(job)


# ── background worker ────────────────────────────────────────────────────────


def _fail(job_id: int, exc: Exception) -> None:
    db = SessionLocal()
    try:
        crud_train_job.update_status(
            db,
            job_id,
            TrainJobStatus.FAILED.value,
            error_message=str(exc)[:2000],
            finished_at=datetime.now(),
        )
    finally:
        db.close()


def _purge_remote(external_job_id: str) -> None:
    """Remove the job's files on the training service once we no longer need them."""
    try:
        with _client() as client:
            client.delete(f"/train/{external_job_id}")
    except httpx.HTTPError as exc:
        logger.warning("failed to purge training job {} on the service: {}", external_job_id, exc)


def _submit(db: Session, job: TrainJob) -> Optional[str]:
    """Build the dataset, upload it to the training service and return its job id."""
    task = crud_task.get(db=db, task_id=job.task_id)
    samples, classes, task_mode = _collect_samples(db, task)
    params = crud_train_job.parse_json(job.params, {}) or {}
    storage = get_storage_backend()

    work_dir = Path(tempfile.mkdtemp(prefix="hetu-train-"))
    handles: List[Any] = []
    try:
        summary = yolo_dataset.build_dataset(
            work_dir=work_dir / "dataset",
            samples=samples,
            classes=classes,
            task_mode=task_mode,
            val_ratio=float(params.get("val_ratio") or settings.YOLO_TRAIN_VAL_RATIO),
            storage=storage,
        )
        if summary.sample_count < settings.YOLO_TRAIN_MIN_SAMPLES:
            raise RuntimeError("Too few samples could be exported as a dataset")
        zip_path = yolo_dataset.zip_dir(work_dir / "dataset", work_dir / "dataset.zip")

        dataset_handle = open(zip_path, "rb")
        handles.append(dataset_handle)
        files = {"dataset": ("dataset.zip", dataset_handle, "application/zip")}
        if job.base_model_id:
            base_model = crud_yolo_model.get(db=db, model_id=job.base_model_id)
            if not base_model:
                raise RuntimeError("Base model no longer exists")
            base_model_handle = open(_materialize(storage, base_model.path, work_dir), "rb")
            handles.append(base_model_handle)
            files["base_model"] = ("base.pt", base_model_handle, "application/octet-stream")

        data = {
            "job_id": str(job.id),
            "task": task_mode,
            "model": params.get("model") or "",
            "epochs": params.get("epochs") or 50,
            "imgsz": params.get("imgsz") or 640,
            "batch": params.get("batch") or 16,
            "patience": params.get("patience") or 20,
            "name": job.name,
        }
        if params.get("device"):
            data["device"] = params["device"]

        with _client(timeout=settings.YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS) as client:
            response = client.post("/train", files=files, data=data)
            response.raise_for_status()
            external_job_id = str(response.json().get("job_id") or job.id)
    finally:
        for handle in handles:
            handle.close()
        yolo_dataset.remove_tree(str(work_dir))

    # Bails out when the user cancelled while the dataset was being built.
    updated = crud_train_job.update_if_active(
        db,
        job.id,
        external_job_id=external_job_id,
        sample_count=summary.sample_count,
        train_count=summary.train_count,
        val_count=summary.val_count,
    )
    if not updated or updated.status not in ACTIVE_STATUSES:
        _purge_remote(external_job_id)
        return None
    return external_job_id


def _poll(job_id: int, external_job_id: str) -> None:
    """Follow the job on the training service until it reaches a terminal state."""
    db = SessionLocal()
    failures = 0
    try:
        with _client() as client:
            while True:
                job = crud_train_job.get(db=db, job_id=job_id)
                if not job or job.status not in ACTIVE_STATUSES:  # cancelled through the API
                    return
                try:
                    response = client.get(f"/train/{external_job_id}")
                    response.raise_for_status()
                    remote = response.json()
                    failures = 0
                except httpx.HTTPError as exc:
                    failures += 1
                    if failures >= MAX_POLL_FAILURES:
                        raise RuntimeError(f"Training service unreachable: {exc}") from exc
                    logger.warning("polling training job {} failed ({}): {}", external_job_id, failures, exc)
                    _sleep(settings.YOLO_TRAIN_POLL_SECONDS)
                    continue

                remote_status = remote.get("status")
                crud_train_job.update_if_active(
                    db,
                    job_id,
                    status=(
                        TrainJobStatus.RUNNING.value
                        if remote_status == TrainJobStatus.RUNNING.value
                        else TrainJobStatus.PENDING.value
                    ),
                    epoch=remote.get("epoch"),
                    total_epochs=remote.get("epochs"),
                    progress=remote.get("progress"),
                    metrics=crud_train_job.dump_json(_json_safe(remote.get("metrics"))),
                    history=crud_train_job.dump_json(
                        _json_safe((remote.get("history") or [])[-settings.YOLO_TRAIN_HISTORY_LIMIT :])
                    ),
                        log_tail=remote.get("log_tail"),
                        started_at=_local_time(remote.get("started_at")),
                    )

                if remote_status == TrainJobStatus.COMPLETED.value:
                    _finalize(db, job_id, external_job_id, remote, client)
                    return
                if remote_status == TrainJobStatus.FAILED.value:
                    crud_train_job.update_status(
                        db,
                        job_id,
                        TrainJobStatus.FAILED.value,
                        error_message=remote.get("error") or "Training failed",
                        finished_at=_local_time(remote.get("finished_at")),
                    )
                    _purge_remote(external_job_id)
                    return
                if remote_status == TrainJobStatus.CANCELLED.value:
                    crud_train_job.update_status(
                        db,
                        job_id,
                        TrainJobStatus.CANCELLED.value,
                        finished_at=_local_time(remote.get("finished_at")),
                    )
                    return
                _sleep(settings.YOLO_TRAIN_POLL_SECONDS)
    finally:
        db.close()


def _format_metric(value) -> str:
    """A metric from the training service, rounded for display; '-' when missing."""
    if value is None or isinstance(value, bool):
        return "-"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "-"
    return f"{number:.4f}" if math.isfinite(number) else "-"


def _build_description(job: TrainJob, task, remote: dict) -> str:
    params = crud_train_job.parse_json(job.params, {}) or {}
    metrics = remote.get("metrics") or {}
    classes = params.get("classes") or []
    mode_label = "实例分割" if job.task_mode == yolo_dataset.SEGMENT else "目标检测"
    lines = [
        "## 模型训练结果",
        "",
        f"- 任务：{task.name}（#{task.id}）",
        f"- 训练方式：{mode_label}",
        f"- 类别：{', '.join(classes)}",
        f"- 样本：{job.sample_count or 0}（训练 {job.train_count or 0} / 验证 {job.val_count or 0}）",
        (
            f"- 参数：模型 {params.get('model')}，epochs {params.get('epochs')}，"
            f"imgsz {params.get('imgsz')}，batch {params.get('batch')}，device {params.get('device') or 'default'}"
        ),
        "",
        "| mAP50 | mAP50-95 | 精确率 | 召回率 |",
        "| --- | --- | --- | --- |",
        "| {} | {} | {} | {} |".format(
            *(_format_metric(metrics.get(key)) for key in ("map50", "map50_95", "precision", "recall"))
        ),
    ]
    return "\n".join(lines) + "\n"


def _finalize(db: Session, job_id: int, external_job_id: str, remote: dict, client: httpx.Client) -> None:
    """Download the best weights and register them in the global model library."""
    job = crud_train_job.get(db=db, job_id=job_id)
    if not job or job.status not in ACTIVE_STATUSES:  # cancelled just before completion
        return
    task = crud_task.get(db=db, task_id=job.task_id)
    storage = get_storage_backend()

    temp_file = tempfile.NamedTemporaryFile(delete=False)
    temp_file.close()
    try:
        with client.stream("GET", f"/train/{external_job_id}/weights/best") as response:
            response.raise_for_status()
            with open(temp_file.name, "wb") as out_file:
                for chunk in response.iter_bytes():
                    out_file.write(chunk)

        # The name shown in the library is derived from the job and made
        # file-system safe; the served file name itself is not trusted.
        safe_name = _sanitize_filename(job.name) or "model"
        original_filename = f"{safe_name}-best.pt"
        storage_path = _build_storage_path(original_filename)
        # Size is read first: the local backend moves the temp file while saving.
        size = os.path.getsize(temp_file.name)
        storage.save_file(local_path=Path(temp_file.name), key=storage_path, content_type="application/octet-stream")

        with begin_transaction(db):
            model = crud_yolo_model.create(
                db=db,
                model=YoloModel(
                    name=f"{job.name}-best",
                    filename=original_filename,
                    path=storage_path,
                    size=size,
                    format=".pt",
                    description=_build_description(job, task, remote),
                    created_by=job.created_by,
                    updated_by=job.created_by,
                ),
            )
    finally:
        try:
            os.remove(temp_file.name)
        except OSError:
            pass

    # Only a job that is still active may complete; a cancel racing with the
    # download leaves the job CANCELLED even though the weights were stored.
    crud_train_job.update_if_active(
        db,
        job_id,
        status=TrainJobStatus.COMPLETED.value,
        output_model_id=model.id,
        finished_at=_local_time(remote.get("finished_at")) or datetime.now(),
    )
    _purge_remote(external_job_id)
    logger.info("Training job {} completed, model {} added to the library", job_id, model.id)


def _run_job(job_id: int) -> None:
    db = SessionLocal()
    try:
        job = crud_train_job.get(db=db, job_id=job_id)
        if not job or job.status not in ACTIVE_STATUSES:  # cancelled before the worker started
            return
        external_job_id = _submit(db, job)
    except Exception as exc:
        logger.opt(exception=exc).error("Training job {} failed to start", job_id)
        _fail(job_id, exc)
        return
    finally:
        db.close()

    try:
        if external_job_id:
            _poll(job_id, external_job_id)
    except Exception as exc:
        logger.opt(exception=exc).error("Training job {} failed", job_id)
        _fail(job_id, exc)


def recover_jobs() -> None:
    """Re-attach to jobs that were still running when the process restarted."""
    db = SessionLocal()
    try:
        active = crud_train_job.list_active(db)
        for job in active:
            if job.external_job_id:
                asyncio.get_event_loop().run_in_executor(None, _run_job_after_restart, job.id, job.external_job_id)
            else:
                crud_train_job.update_status(
                    db,
                    job.id,
                    TrainJobStatus.FAILED.value,
                    error_message="Service restarted before the dataset was submitted",
                    finished_at=datetime.now(),
                )
        if active:
            logger.info("Recovered {} active training job(s)", len(active))
    finally:
        db.close()


def _run_job_after_restart(job_id: int, external_job_id: str) -> None:
    try:
        _poll(job_id, external_job_id)
    except Exception as exc:
        logger.opt(exception=exc).error("Recovered training job {} failed", job_id)
        _fail(job_id, exc)
