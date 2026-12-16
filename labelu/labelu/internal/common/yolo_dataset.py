"""Export annotated task samples as a YOLO training dataset.

The output directory follows the layout ultralytics expects::

    images/train/*.jpg   images/val/*.jpg
    labels/train/*.txt   labels/val/*.txt
    data.yaml

Only rectTool (bounding boxes) and polygonTool (segmentation) annotations are
trainable. A task is trained as "segment" when it has polygon annotations,
otherwise as "detect".
"""
import io
import json
import random
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, List, Optional, Sequence, Tuple

import httpx
from loguru import logger
from PIL import Image
from fastapi import status

from labelu.internal.common.config import settings
from labelu.internal.common.error_code import ErrorCode, LabelUException
from labelu.internal.common.storage import StorageBackend, get_storage_backend

DETECT = "detect"
SEGMENT = "segment"
TRAINABLE_TOOLS = ("rectTool", "polygonTool")
DATA_YAML = "data.yaml"

# Image formats ultralytics can read. Anything else is re-encoded as PNG.
SUPPORTED_IMAGE_FORMATS = {"bmp", "dng", "jpg", "jpeg", "mpo", "png", "tif", "tiff", "webf", "pfm", "heic"}


@dataclass
class DatasetSummary:
    sample_count: int
    train_count: int
    val_count: int
    skipped_count: int


def parse_json(raw: Any, fallback: Any) -> Any:
    if not raw:
        return fallback
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


def _tool_configs(task_config: dict) -> dict:
    """Map trainable tool name -> its config for a task config."""
    tools = {}
    for tool in (task_config or {}).get("tools", []) or []:
        tool_name = tool.get("tool")
        if tool_name in TRAINABLE_TOOLS:
            tools[tool_name] = tool.get("config", {}) or {}
    return tools


def collect_classes(task_config: dict) -> List[str]:
    """Class names in class-id order, taken from rectTool/polygonTool attributes."""
    classes: List[str] = []
    for tool_config in _tool_configs(task_config).values():
        for attr in tool_config.get("attributes", []) or []:
            name = attr.get("value") or attr.get("key")
            if name and str(name) not in classes:
                classes.append(str(name))
    return classes


def sample_result(sample) -> dict:
    """Parsed annotation result of a sample, or {} when it has none."""
    data = parse_json(getattr(sample, "data", None), {})
    result = data.get("result") if isinstance(data, dict) else None
    parsed = parse_json(result, {})
    return parsed if isinstance(parsed, dict) else {}


def _shapes(result: dict, tool_name: str) -> List[dict]:
    tool_result = result.get(tool_name) or {}
    if isinstance(tool_result, list):  # tolerate a bare list of shapes
        return tool_result
    return tool_result.get("result", []) or []


def has_annotations(result: dict) -> bool:
    return any(_shapes(result, tool) for tool in TRAINABLE_TOOLS)


def resolve_mode(task_config: dict, samples: Sequence) -> Tuple[List[str], str]:
    """Return (classes, task_mode) for a task, or raise when it cannot be trained."""
    classes = collect_classes(task_config)
    if not classes:
        raise LabelUException(
            code=ErrorCode.CODE_58003_TRAIN_NO_CLASSES,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    has_polygons = any(_shapes(sample_result(sample), "polygonTool") for sample in samples)
    mode = SEGMENT if has_polygons else DETECT
    return classes, mode


def _clamped(value: float, upper: float) -> float:
    return min(max(value, 0.0), upper)


def _box_line(class_id: int, x1: float, y1: float, x2: float, y2: float, width: int, height: int) -> Optional[str]:
    """YOLO detect line for a box given by two pixel corners."""
    x1, y1 = _clamped(x1, width), _clamped(y1, height)
    x2, y2 = _clamped(x2, width), _clamped(y2, height)
    if x2 - x1 <= 0 or y2 - y1 <= 0:
        return None
    cx, cy = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
    return f"{class_id} {cx:.6f} {cy:.6f} {(x2 - x1) / width:.6f} {(y2 - y1) / height:.6f}"


def _points_xy(points: Iterable, width: int, height: int) -> List[Tuple[float, float]]:
    """Clamped pixel coordinates of a polygon, or [] when any point is malformed."""
    coords = []
    for point in points or []:
        try:
            if isinstance(point, dict):
                px, py = float(point["x"]), float(point["y"])
            else:
                px, py = float(point[0]), float(point[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return []
        coords.append((_clamped(px, width), _clamped(py, height)))
    return coords


def _polygon_line(class_id: int, coords: Sequence[Tuple[float, float]], width: int, height: int) -> Optional[str]:
    if len(coords) < 3:
        return None
    values = [f"{value / size:.6f}" for x, y in coords for value, size in ((x, width), (y, height))]
    return f"{class_id} " + " ".join(values)


def annotation_lines(result: dict, classes: List[str], task_mode: str, width: int, height: int) -> List[str]:
    """YOLO label lines for one image, given its pixel size."""
    if width <= 0 or height <= 0:
        return []
    class_ids = {name: index for index, name in enumerate(classes)}
    lines: List[str] = []
    for tool_name in TRAINABLE_TOOLS:
        for shape in _shapes(result, tool_name):
            if shape.get("valid") is False:
                continue
            class_id = class_ids.get(shape.get("label"))
            if class_id is None:
                continue
            if tool_name == "rectTool":
                x, y = shape.get("x", 0), shape.get("y", 0)
                coords = [
                    (x, y),
                    (x + shape.get("width", 0), y),
                    (x + shape.get("width", 0), y + shape.get("height", 0)),
                    (x, y + shape.get("height", 0)),
                ]
            else:
                coords = shape.get("points") or shape.get("pointList") or []
            pixel_coords = _points_xy(coords, width, height)
            if not pixel_coords:
                continue
            if task_mode == SEGMENT:
                line = _polygon_line(class_id, pixel_coords, width, height)
            else:
                xs, ys = [c[0] for c in pixel_coords], [c[1] for c in pixel_coords]
                line = _box_line(class_id, min(xs), min(ys), max(xs), max(ys), width, height)
            if line:
                lines.append(line)
    return lines


def _open_image(storage: StorageBackend, attachment) -> Image.Image:
    """Open a sample image from local storage, remote storage or a data source."""
    local_path = storage.get_local_path(attachment.path) if getattr(attachment, "path", None) else None
    if local_path and local_path.exists():
        return Image.open(local_path)

    if getattr(attachment, "data_source_id", None) and getattr(attachment, "data_source", None):
        from labelu.internal.application.service.datasource import get_presigned_url

        url = get_presigned_url(attachment.data_source, attachment.path)
    else:
        url = storage.get_read_url(attachment.path)
    response = httpx.get(url, timeout=settings.YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS)
    response.raise_for_status()
    return Image.open(io.BytesIO(response.content))


def _slug(value: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(value or "").stem).strip("_")
    return stem[:40] or "img"


def _output_format(image: Image.Image) -> str:
    image_format = (image.format or "").lower()
    image_format = {"jpeg": "jpg"}.get(image_format, image_format)
    return image_format if image_format in SUPPORTED_IMAGE_FORMATS else "png"


def _write_image(image: Image.Image, target: Path, file_format: str) -> None:
    if file_format == "jpg" and image.mode not in ("RGB", "L", "CMYK"):
        image = image.convert("RGB")
    save_format = "JPEG" if file_format == "jpg" else file_format.upper()
    image.save(target, format=save_format)


def _write_data_yaml(path: Path, classes: List[str]) -> None:
    # JSON string literals are valid YAML, so this avoids a PyYAML dependency
    # while still quoting arbitrary (e.g. Chinese) class names safely.
    lines = ["train: images/train", "val: images/val", "names:"]
    lines += [f"  {index}: {json.dumps(name, ensure_ascii=False)}" for index, name in enumerate(classes)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_dataset(
    work_dir: Path,
    samples: Sequence,
    classes: List[str],
    task_mode: str,
    val_ratio: float,
    storage: Optional[StorageBackend] = None,
    seed: int = 42,
) -> DatasetSummary:
    """Write a YOLO dataset for `samples` into `work_dir` and summarize it.

    Samples are shuffled with `seed` and split into train/val. Samples without a
    usable annotation (no trainable shape, unknown class or unreadable image) are
    skipped and counted.
    """
    storage = storage or get_storage_backend()
    work_dir = Path(work_dir)
    for split in ("train", "val"):
        (work_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (work_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

    usable = []
    skipped = 0
    for sample in samples:
        result = sample_result(sample)
        if not has_annotations(result) or getattr(sample, "file", None) is None:
            skipped += 1
            continue
        usable.append((sample, result))

    order = list(range(len(usable)))
    random.Random(seed).shuffle(order)
    val_count = min(len(usable) - 1, max(1, round(len(usable) * val_ratio))) if len(usable) >= 2 else 0
    split_of = {index: "val" for index in order[:val_count]}

    train_count = 0
    written_val = 0
    for index, (sample, result) in enumerate(usable):
        attachment = sample.file
        split = split_of.get(index, "train")
        stem = f"s{sample.id}_{_slug(attachment.filename or attachment.url or '')}"
        try:
            with _open_image(storage, attachment) as image:
                rotate = result.get("rotate", 0)
                if rotate:
                    image = image.rotate(rotate, expand=True)
                lines = annotation_lines(result, classes, task_mode, image.width, image.height)
                if not lines:
                    skipped += 1
                    continue
                file_format = _output_format(image)
                _write_image(image, work_dir / "images" / split / f"{stem}.{file_format}", file_format)
        except Exception as exc:
            logger.warning("training export: sample {} skipped: {}", getattr(sample, "id", None), exc)
            skipped += 1
            continue
        (work_dir / "labels" / split / f"{stem}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if split == "val":
            written_val += 1
        else:
            train_count += 1

    _write_data_yaml(work_dir / DATA_YAML, classes)
    return DatasetSummary(
        sample_count=train_count + written_val,
        train_count=train_count,
        val_count=written_val,
        skipped_count=skipped,
    )


def zip_dir(source_dir: Path, zip_path: Path) -> Path:
    """Zip `source_dir` with paths relative to it (no top-level folder)."""
    source_dir = Path(source_dir)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source_dir.rglob("*")):
            if path.is_file():
                archive.write(path, arcname=path.relative_to(source_dir).as_posix())
    return zip_path


def remove_tree(path: Optional[str]) -> None:
    if path:
        shutil.rmtree(path, ignore_errors=True)
