from typing import Literal, Union

from pydantic import BaseModel, Field


class AutoLabelCommand(BaseModel):
    overwrite: bool = Field(default=True, description="overwrite latest ai-generated pre-annotation")
    template_id: Union[int, None] = Field(default=None, description="reserved prompt template id")
    prompt: Union[str, None] = Field(default=None, description="optional prompt override")
    filter_by_labels: bool = Field(default=True, description="only keep results matching configured labels")


class BatchAutoLabelCommand(BaseModel):
    filter_by_labels: bool = Field(default=True, description="only keep results matching configured labels")
    sample_id: int | None = Field(default=None, gt=0)
    detector: Literal["yolo", "sam3"] = "yolo"
    model_id: int | None = Field(default=None, gt=0, description="YOLO library model; omit for built-in YOLO11n")
    stride: int = Field(default=5, ge=1, le=300)
    labels: str = Field(default="", max_length=256)
