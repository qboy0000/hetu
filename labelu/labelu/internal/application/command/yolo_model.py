from typing import Union

from fastapi import File, UploadFile
from pydantic import BaseModel, Field


class UploadYoloModelCommand(BaseModel):
    name: Union[str, None] = Field(
        default=None, max_length=128, description="Display name, defaults to file name"
    )
    description: Union[str, None] = Field(
        default=None, description="Optional description"
    )
    file: UploadFile = File(...)


# 与 YoloModel.description 的 Text 列容量（MySQL 64KB）保持安全余量
DESCRIPTION_MAX_LENGTH = 60000


class UpdateYoloModelCommand(BaseModel):
    """Partial update of model metadata; omitted fields are left unchanged."""

    name: Union[str, None] = Field(default=None, max_length=128, description="Display name")
    description: Union[str, None] = Field(
        default=None,
        max_length=DESCRIPTION_MAX_LENGTH,
        description="Optional description, Markdown formatted",
    )
