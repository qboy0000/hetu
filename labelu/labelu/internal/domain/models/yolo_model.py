from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.schema import Index

from labelu.internal.common.db import Base


class YoloModel(Base):
    """A YOLO weight file uploaded to the global model library.

    Global means the model is not scoped to a task: any authenticated user may
    list/download it. Only the uploader may delete it.
    """

    __tablename__ = "yolo_model"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    name = Column(String(128), nullable=False, comment="Display name")
    filename = Column(String(256), nullable=False, comment="Original file name")
    path = Column(Text, nullable=False, comment="Key in the storage backend")
    size = Column(BigInteger, nullable=False, default=0, comment="File size in bytes")
    format = Column(String(16), nullable=False, comment="Weight format, e.g. .pt")
    description = Column(Text, nullable=True, comment="Optional description")
    created_by = Column(Integer, ForeignKey("user.id"), index=True)
    updated_by = Column(Integer, ForeignKey("user.id"))
    created_at = Column(
        DateTime(timezone=True), default=datetime.now, comment="Created time"
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=datetime.now,
        onupdate=datetime.now,
        comment="Updated time",
    )
    deleted_at = Column(DateTime, index=True, comment="Soft delete time")

    Index("idx_yolo_model_id_deleted_at", id, deleted_at)
