"""YOLO training service for hetu.

labelu POSTs a dataset zip plus hyper-parameters, then polls the job until the
trained weights can be downloaded. The API is documented in README.md.

Jobs run one at a time on a single worker thread because a training occupies
the whole accelerator; further submissions wait in a queue.
"""
import argparse
import hashlib
import math
import os
import queue
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, Optional

import uvicorn
import yaml
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from ultralytics import YOLO

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"
STATUS_CANCELLED = "CANCELLED"
ACTIVE_STATUSES = (STATUS_QUEUED, STATUS_RUNNING)

# Becomes a file name here, so it is restricted to a strict allowlist.
MODEL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
JOB_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TASK_MODES = ("detect", "segment")

DATA_DIR = Path(os.environ.get("YOLO_TRAIN_DATA_DIR", "/data"))
TRAIN_DEVICE = os.getenv("YOLO_TRAIN_DEVICE", "").strip()
# Official weights baked into the image; see fetch_weights.py.
WEIGHTS_DIR = Path(os.environ.get("YOLO_TRAIN_WEIGHTS_DIR", "/opt/yolo-weights"))
MAX_UPLOAD_BYTES = int(os.environ.get("YOLO_TRAIN_MAX_UPLOAD_MB", "20480")) * 1024 * 1024
LOG_LINES = 200
# Validation (single-image inference) uploads. Models are cached in memory so
# picking the same library model again does not reload its weights every time.
VALIDATION_SUFFIXES = (".pt", ".onnx")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")
MAX_IMAGE_BYTES = 20 * 1024 * 1024
VALIDATION_MODELS_DIR = DATA_DIR / "validation_models"
VALIDATION_CACHE: Dict[str, Any] = {}
VALIDATION_LOCK = threading.Lock()
VALIDATION_CACHE_SIZE = 3
# Metrics shown in the log line, in this order, when the task reports them.
HEADLINE_METRICS = ("box_loss", "cls_loss", "seg_loss", "precision", "recall", "map50", "map50_95")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _number(value: Any) -> Optional[float]:
    """A finite float, or None for NaN/inf and anything non-numeric."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


class TrainingCancelled(Exception):
    """Raised inside ultralytics callbacks once a cancel was requested."""


class Job:
    def __init__(self, job_id: str, params: Dict[str, Any]) -> None:
        self.id = job_id
        self.params = params
        self.status = STATUS_QUEUED
        self.epoch = 0
        self.epochs = int(params.get("epochs") or 0)
        # Batch position inside the current epoch, for a finer progress bar.
        self.batch = 0
        self.batches = 0
        self.progress = 0
        self.metrics: Dict[str, Any] = {}
        self.history: list = []
        self.error: Optional[str] = None
        self.weights: Dict[str, str] = {}
        self.cancel_requested = False
        self.log_tail: Deque[str] = deque(maxlen=LOG_LINES)
        self.created_at = _now()
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None
        self.dir = DATA_DIR / "jobs" / job_id

    def log(self, line: str) -> None:
        self.log_tail.append(f"[{datetime.now().strftime('%H:%M:%S')}] {line}")

    def snapshot(self) -> Dict[str, Any]:
        started = self.started_at and datetime.fromisoformat(self.started_at)
        finished = self.finished_at and datetime.fromisoformat(self.finished_at)
        elapsed = (finished or datetime.now(timezone.utc)) - started if started else None
        return {
            "job_id": self.id,
            "status": self.status,
            "epoch": self.epoch,
            "epochs": self.epochs,
            "batch": self.batch,
            "batches": self.batches,
            "progress": self.progress,
            "metrics": self.metrics,
            "history": self.history,
            "log_tail": "\n".join(self.log_tail),
            "error": self.error,
            "weights": self.weights,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "elapsed_seconds": round(elapsed.total_seconds(), 1) if elapsed else None,
        }


JOBS: Dict[str, Job] = {}
JOBS_LOCK = threading.Lock()
WORK_QUEUE: "queue.Queue[Job]" = queue.Queue()
_current = threading.local()

app = FastAPI(title="hetu yolo-train", version="1.0.0")


# ── metrics ───────────────────────────────────────────────────────────────────


def summarize(raw: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Flatten ultralytics metric names such as ``metrics/mAP50(B)`` to ``map50``.

    Training and validation losses share a suffix (``train/box_loss`` vs
    ``val/box_loss``), so validation ones get a ``val_`` prefix.
    """
    summary: Dict[str, Optional[float]] = {}
    for key, value in (raw or {}).items():
        group, _, name = key.partition("/")
        if group == "lr":
            continue
        number = _number(value)
        if number is None:
            continue
        name = re.sub(r"\([BM]\)$", "", name).replace("-", "_").replace(" ", "_").lower()
        summary[f"val_{name}" if group == "val" else name] = number
    return summary


def _headline(metrics: Dict[str, Any]) -> str:
    return "  ".join(f"{key}={metrics[key]:.4f}" for key in HEADLINE_METRICS if key in metrics)


def _on_epoch_end(trainer) -> None:
    job: Optional[Job] = getattr(_current, "job", None)
    if job is None:
        return
    # After the last epoch ultralytics runs one more validation with its epoch
    # counter past the end; that refreshes the last entry instead of adding one.
    epochs = int(trainer.epochs)
    final_pass = int(trainer.epoch) + 1 > epochs
    epoch = min(int(trainer.epoch) + 1, epochs)
    metrics = summarize(trainer.metrics)
    job.epoch, job.epochs = epoch, epochs
    # 100% is only reported once the weights have been written.
    job.progress = min(99, round(100 * epoch / epochs))
    job.metrics = metrics
    if final_pass:
        if job.history:
            job.history[-1].update(metrics)
        job.log(f"final validation  {_headline(metrics)}")
        return
    job.history.append({"epoch": epoch, **metrics})
    job.log(f"epoch {epoch}/{epochs}  {_headline(metrics)}")
    if job.cancel_requested:
        raise TrainingCancelled()


def _on_epoch_start(trainer) -> None:
    job: Optional[Job] = getattr(_current, "job", None)
    if job is not None:
        job.batch = 0
        job.batches = len(trainer.train_loader)


def _on_batch_end(trainer) -> None:
    """Track progress batch by batch and log a line a few times per epoch."""
    job: Optional[Job] = getattr(_current, "job", None)
    if job is None:
        return
    epochs = max(1, int(trainer.epochs))
    batches = job.batches or 1
    job.batch += 1
    job.epoch = min(int(trainer.epoch) + 1, epochs)
    # 100% is only reported once the weights have been written.
    job.progress = min(99, int(100 * ((int(trainer.epoch) * batches) + job.batch) / (epochs * batches)))
    if job.batch == 1 or job.batch % max(1, batches // 5) == 0 or job.batch == batches:
        losses = {name: float(value) for name, value in (getattr(trainer, "tloss", None) or {}).items()}
        details = " ".join(f"{value:.4f}" for value in losses.values())
        job.log(
            f"epoch {job.epoch}/{epochs} batch {job.batch}/{batches}  loss {sum(losses.values()):.4f}"
            + (f" [{details}]" if details else "")
        )
    if job.cancel_requested:
        raise TrainingCancelled()


# ── training ──────────────────────────────────────────────────────────────────


def _extract_zip(zip_path: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            # Reject members that would write outside the dataset directory.
            if not (target / member.filename).resolve().is_relative_to(root):
                raise ValueError(f"zip entry escapes the dataset directory: {member.filename}")
        archive.extractall(target)


def _write_data_yaml(yaml_path: Path, dataset_dir: Path) -> None:
    """Point ``path`` at the extracted directory so relative split paths resolve."""
    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    data["path"] = str(dataset_dir)
    yaml_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _resolve_weights(name: str) -> str:
    """A local copy of an official weight file, or the name for ultralytics to download.

    Weights fetched at runtime by ultralytics land in its settings directory on
    the data volume, so each model is downloaded once per deployment.
    """
    from ultralytics.utils import SETTINGS

    for directory in (WEIGHTS_DIR, Path(SETTINGS["weights_dir"])):
        local = directory / name
        if local.is_file():
            return str(local)
    return name


def train(job: Job) -> None:
    dataset_dir = job.dir / "dataset"
    _extract_zip(job.dir / "dataset.zip", dataset_dir)
    yaml_path = dataset_dir / "data.yaml"
    _write_data_yaml(yaml_path, dataset_dir)

    params = job.params
    segment = params["task"] == "segment"
    base_model = job.dir / "base.pt"
    if base_model.exists():
        weights = str(base_model)
    else:
        weights = _resolve_weights(f"{params['model']}{'-seg' if segment else ''}.pt")
    job.log(f"task={params['task']} model={weights} device={TRAIN_DEVICE or 'auto'}")
    job.log(f"dataset={dataset_dir} epochs={params['epochs']} imgsz={params['imgsz']} batch={params['batch']}")

    model = YOLO(weights)
    model.add_callback("on_fit_epoch_end", _on_epoch_end)
    model.add_callback("on_train_epoch_start", _on_epoch_start)
    model.add_callback("on_train_batch_end", _on_batch_end)
    options: Dict[str, Any] = {}
    if TRAIN_DEVICE:
        options["device"] = TRAIN_DEVICE
    model.train(
        data=str(yaml_path),
        epochs=params["epochs"],
        imgsz=params["imgsz"],
        batch=params["batch"],
        patience=params["patience"],
        workers=params["workers"],
        seed=42,
        plots=False,
        verbose=False,
        project=str(job.dir / "run"),
        name="train",
        exist_ok=True,
        **options,
    )

    trainer = model.trainer
    for kind, source in (("best", getattr(trainer, "best", None)), ("last", getattr(trainer, "last", None))):
        if source and Path(source).exists():
            shutil.copyfile(source, job.dir / f"{kind}.pt")
            job.weights[kind] = f"{kind}.pt"
    if "best" not in job.weights:
        raise RuntimeError("training finished without producing best.pt")
    job.log("done: best.pt is ready")


def _worker() -> None:
    while True:
        job = WORK_QUEUE.get()
        if job.status == STATUS_CANCELLED:  # cancelled while queued
            continue
        _current.job = job
        job.status = STATUS_RUNNING
        job.started_at = _now()
        try:
            train(job)
            job.status = STATUS_COMPLETED
            job.progress = 100
        except TrainingCancelled:
            job.status = STATUS_CANCELLED
            job.log("cancelled")
        except Exception as exc:
            job.status = STATUS_FAILED
            job.error = f"{type(exc).__name__}: {exc}"[:2000]
            job.log(f"failed: {job.error}")
        finally:
            job.finished_at = _now()
            _current.job = None
            # The dataset and the raw run directory are large; only the weights are kept.
            shutil.rmtree(job.dir / "dataset", ignore_errors=True)
            shutil.rmtree(job.dir / "run", ignore_errors=True)
            (job.dir / "dataset.zip").unlink(missing_ok=True)


def _get_job(job_id: str) -> Job:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job


async def _save_upload(upload: UploadFile, target: Path) -> int:
    size = 0
    with target.open("wb") as out_file:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="upload exceeds the size limit")
            out_file.write(chunk)
    return size


# ── API ───────────────────────────────────────────────────────────────────────


@app.get("/health")
def health() -> Dict[str, Any]:
    import torch

    return {
        "status": "ok",
        "torch": torch.__version__,
        "cuda": torch.cuda.is_available(),
        "queued_or_running": sum(1 for job in list(JOBS.values()) if job.status in ACTIVE_STATUSES),
        "data_dir": str(DATA_DIR),
    }



# ── Single-image validation ─────────────────────────────────────────────────


def _validation_model(path: Path):
    """Load (and memoize) a YOLO model; weights are identified by their digest."""
    key = str(path)
    with VALIDATION_LOCK:
        model = VALIDATION_CACHE.get(key)
        if model is None:
            model = YOLO(key)
            if len(VALIDATION_CACHE) >= VALIDATION_CACHE_SIZE:
                VALIDATION_CACHE.pop(next(iter(VALIDATION_CACHE)))
            VALIDATION_CACHE[key] = model
        return model


def _run_validation(weights_path: Path, image_path: Path, conf: float) -> Dict[str, Any]:
    start = time.perf_counter()
    model = _validation_model(weights_path)
    results = model.predict(source=str(image_path), conf=conf, verbose=False)
    result = results[0]
    height, width = (int(value) for value in result.orig_shape[:2])
    names = result.names or {}
    boxes = result.boxes
    masks = result.masks.xy if result.masks is not None else None
    detections = []
    if boxes is not None:
        for index in range(len(boxes)):
            class_id = int(boxes.cls[index].item())
            polygon = None
            if masks is not None and index < len(masks):
                polygon = [
                    [round(float(x), 2), round(float(y), 2)]
                    for x, y in masks[index].tolist()
                ]
            detections.append({
                "class_id": class_id,
                "label": str(names.get(class_id, class_id)),
                "confidence": round(float(boxes.conf[index].item()), 4),
                "bbox": [round(float(value), 2) for value in boxes.xyxy[index].tolist()],
                "polygon": polygon,
            })
    return {
        "model": weights_path.name,
        "width": width,
        "height": height,
        "conf": conf,
        "task": "segment" if masks is not None else "detect",
        "detections": detections,
        "elapsed_ms": int((time.perf_counter() - start) * 1000),
    }


@app.post("/track-video")
def track_video(
    video: UploadFile = File(...),
    weights: Optional[UploadFile] = File(None),
    detector: str = Form("yolo", pattern="^(yolo|sam3)$"),
    stride: int = Form(5, ge=1, le=300),
    labels: str = Form("", max_length=256),
):
    from video_tracking import track

    if video.size and video.size > MAX_UPLOAD_BYTES:
        raise HTTPException(413, detail="Video exceeds the size limit")
    with tempfile.TemporaryDirectory() as directory:
        model_path = WEIGHTS_DIR / "yolo11n.pt"
        if weights is not None:
            suffix = Path(weights.filename or "").suffix.lower()
            if detector != "yolo" or suffix not in VALIDATION_SUFFIXES:
                raise HTTPException(422, detail="YOLO tracking requires .pt or .onnx weights")
            if weights.size and weights.size > MAX_UPLOAD_BYTES:
                raise HTTPException(413, detail="Weights exceed the size limit")
            model_path = Path(directory) / f"model{suffix}"
            with model_path.open("wb") as output:
                shutil.copyfileobj(weights.file, output)
        path = Path(directory) / "input.mp4"
        with path.open("wb") as output:
            shutil.copyfileobj(video.file, output)
        result = track(path, detector, stride, labels, model_path)
        if weights is not None:
            result["custom_weights"] = True
        return result


@app.post("/predict")
async def predict(
    image: UploadFile = File(...),
    weights: UploadFile = File(...),
    conf: float = Form(0.25, ge=0.0, le=1.0),
) -> Dict[str, Any]:
    """Run a library model on one uploaded image and return its detections."""
    weights_suffix = Path(weights.filename or "").suffix.lower()
    image_suffix = Path(image.filename or "").suffix.lower()
    if weights_suffix not in VALIDATION_SUFFIXES:
        raise HTTPException(400, detail="validation only supports .pt or .onnx weights")
    if image_suffix not in IMAGE_SUFFIXES:
        raise HTTPException(400, detail="unsupported image format")

    image_bytes = await image.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(413, detail="image exceeds the 20MB limit")
    weights_bytes = await weights.read(MAX_UPLOAD_BYTES + 1)
    if len(weights_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, detail="weights exceed the size limit")

    VALIDATION_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    weights_path = VALIDATION_MODELS_DIR / f"{hashlib.sha256(weights_bytes).hexdigest()[:32]}{weights_suffix}"
    if not weights_path.exists():
        temp_path = weights_path.with_suffix(weights_suffix + ".tmp")
        temp_path.write_bytes(weights_bytes)
        temp_path.replace(weights_path)

    with tempfile.TemporaryDirectory(prefix="validate-") as tmp:
        image_path = Path(tmp) / f"image{image_suffix}"
        image_path.write_bytes(image_bytes)
        return await run_in_threadpool(_run_validation, weights_path, image_path, conf)


@app.post("/train", status_code=202)
async def submit(
    dataset: UploadFile = File(...),
    job_id: str = Form(...),
    base_model: Optional[UploadFile] = File(None),
    model: str = Form("yolo11n"),
    task: str = Form("detect"),
    epochs: int = Form(50, ge=1, le=1000),
    imgsz: int = Form(640, ge=32, le=4096),
    batch: int = Form(16, ge=1, le=1024),
    patience: int = Form(20, ge=0, le=1000),
    workers: int = Form(2, ge=0, le=32),
    name: str = Form("", max_length=128),
) -> Dict[str, Any]:
    if not JOB_ID.match(job_id):
        raise HTTPException(status_code=400, detail="job_id must match [A-Za-z0-9_-]{1,64}")
    if not MODEL_NAME.match(model):
        raise HTTPException(status_code=400, detail="invalid model name")
    if task not in TASK_MODES:
        raise HTTPException(status_code=400, detail="task must be detect or segment")

    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None and job.status in ACTIVE_STATUSES:
            raise HTTPException(status_code=409, detail="job_id is already queued or running")
        job = Job(
            job_id,
            {
                "model": model,
                "task": task,
                "epochs": epochs,
                "imgsz": imgsz,
                "batch": batch,
                "patience": patience,
                "workers": workers,
                "name": name,
            },
        )
        job.dir.mkdir(parents=True, exist_ok=True)
        JOBS[job_id] = job

    try:
        await _save_upload(dataset, job.dir / "dataset.zip")
        if base_model is not None and base_model.filename:
            await _save_upload(base_model, job.dir / "base.pt")
    except Exception:
        shutil.rmtree(job.dir, ignore_errors=True)
        with JOBS_LOCK:
            JOBS.pop(job_id, None)
        raise
    finally:
        await dataset.close()
        if base_model is not None:
            await base_model.close()

    job.log("queued")
    WORK_QUEUE.put(job)
    return job.snapshot()


@app.get("/train")
def list_jobs() -> Dict[str, Any]:
    with JOBS_LOCK:
        jobs = sorted(JOBS.values(), key=lambda item: item.created_at, reverse=True)
    return {"jobs": [job.snapshot() for job in jobs]}


@app.get("/train/{job_id}")
def get_job(job_id: str) -> Dict[str, Any]:
    return _get_job(job_id).snapshot()


@app.get("/train/{job_id}/weights/{kind}")
def download_weights(job_id: str, kind: str):
    if kind not in ("best", "last"):
        raise HTTPException(status_code=404, detail="unknown weights kind")
    job = _get_job(job_id)
    filename = job.weights.get(kind)
    path = job.dir / filename if filename else None
    if not path or not path.exists():
        raise HTTPException(status_code=404, detail=f"{kind} weights are not available")
    return FileResponse(path, filename=f"{kind}.pt", media_type="application/octet-stream")


@app.delete("/train/{job_id}")
def cancel_or_purge(job_id: str) -> Dict[str, Any]:
    """Cancel a queued/running job, or delete the files of a finished one."""
    job = _get_job(job_id)
    job.cancel_requested = True
    was_active = job.status in ACTIVE_STATUSES
    if was_active:
        if job.status == STATUS_QUEUED:
            job.status = STATUS_CANCELLED
            job.finished_at = _now()
            job.log("cancelled while queued")
    else:
        shutil.rmtree(job.dir, ignore_errors=True)
        job.weights = {}
    return {**job.snapshot(), "cancelled": was_active}


def _seed_weights() -> None:
    """Expose the baked-in weights where ultralytics looks for downloads.

    It fetches ``yolo11n.pt`` for its AMP check on CUDA devices even when the
    trained model is another one; a link here keeps that check offline.
    """
    from ultralytics.utils import SETTINGS

    weights_dir = Path(SETTINGS["weights_dir"])
    weights_dir.mkdir(parents=True, exist_ok=True)
    for source in WEIGHTS_DIR.glob("*.pt"):
        target = weights_dir / source.name
        if not target.exists():
            target.symlink_to(source)


def main() -> None:
    parser = argparse.ArgumentParser(description="YOLO training service for hetu")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    (DATA_DIR / "jobs").mkdir(parents=True, exist_ok=True)
    _seed_weights()
    threading.Thread(target=_worker, name="yolo-train-worker", daemon=True).start()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
