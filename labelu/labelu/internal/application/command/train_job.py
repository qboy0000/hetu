import re
from typing import Optional

from pydantic import BaseModel, Field

# Base weights offered when no uploaded model is chosen. The training service
# appends "-seg" for segmentation tasks and ".pt" for the file name.
DEFAULT_BASE_MODEL = "yolo11n"
# The name becomes a file name on the training service, so it is limited to a
# strict allowlist rather than trusted as free text.
MODEL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$"
_MODEL_NAME = re.compile(MODEL_NAME_PATTERN)


def is_valid_model_name(value: str) -> bool:
    return bool(_MODEL_NAME.match(value))


class CreateTrainJobCommand(BaseModel):
    """Request to train a YOLO model on the annotated samples of a task."""

    name: Optional[str] = Field(default=None, max_length=128, description="Defaults to the task name")
    # Row of the global model library to start from; must be a .pt file. Omit to
    # use the official pretrained weights of `model`.
    base_model_id: Optional[int] = Field(default=None)
    # A built-in pattern constraint is used on purpose: the request validation
    # error handler of this app cannot render errors raised by custom validators.
    model: str = Field(
        default=DEFAULT_BASE_MODEL,
        pattern=MODEL_NAME_PATTERN,
        description="Base model name, e.g. yolo11n, yolov8s",
    )
    epochs: int = Field(default=50, ge=1, le=1000)
    imgsz: int = Field(default=640, ge=32, le=4096)
    batch: int = Field(default=16, ge=1, le=1024)
    # Torch device understood by ultralytics: "cpu", "0" or "0,1". None lets the
    # training service pick its default.
    device: Optional[str] = Field(default=None, max_length=16)
    patience: int = Field(default=20, ge=0, le=1000, description="Early stopping patience, 0 disables")
    val_ratio: Optional[float] = Field(
        default=None, gt=0.0, lt=1.0, description="Share of samples held out for validation"
    )
