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
