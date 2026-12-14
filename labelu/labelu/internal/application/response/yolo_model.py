from datetime import datetime
from typing import Union

from pydantic import BaseModel, Field


class YoloModelResponse(BaseModel):
    id: Union[int, None] = Field(default=None, description="Model id")
    name: Union[str, None] = Field(default=None, description="Display name")
    filename: Union[str, None] = Field(default=None, description="Original file name")
    format: Union[str, None] = Field(default=None, description="Weight format, e.g. .pt")
    size: Union[int, None] = Field(default=None, description="File size in bytes")
    description: Union[str, None] = Field(default=None, description="Optional description")
    url: Union[str, None] = Field(default=None, description="Read/download URL")
    storage_backend: Union[str, None] = Field(default=None, description="local or s3")
    created_by: Union[int, None] = Field(default=None)
    created_at: Union[datetime, None] = Field(default=None)
    updated_at: Union[datetime, None] = Field(default=None)
