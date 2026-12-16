from datetime import datetime
from enum import Enum

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, String, Text

from labelu.internal.common.db import Base


class TrainJobStatus(str, Enum):
    """Lifecycle of a model training job.

    PENDING: the dataset is being built or the job is queued in the training
    service. RUNNING: the service is training. The other three are terminal.
    """

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


# Statuses from which a job can still be cancelled.
ACTIVE_STATUSES = (TrainJobStatus.PENDING.value, TrainJobStatus.RUNNING.value)


class TrainJob(Base):
    """A YOLO training run created from the annotated samples of one task."""

    __tablename__ = "train_job"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    task_id = Column(Integer, ForeignKey("task.id"), index=True, nullable=False)
    name = Column(String(128), nullable=False)
    # Row in the global yolo_model library used as the starting weights.
    base_model_id = Column(Integer, nullable=True)
    # YOLO head the training targets: "detect" (rectTool) or "segment" (polygonTool).
    task_mode = Column(String(16), nullable=False, default="detect")
    status = Column(String(32), default=TrainJobStatus.PENDING.value, index=True)
    # JSON: the hyper-parameters sent to the training service plus the class list.
    params = Column(Text, nullable=True)
    sample_count = Column(Integer, default=0)
    train_count = Column(Integer, default=0)
    val_count = Column(Integer, default=0)
    epoch = Column(Integer, default=0)
    total_epochs = Column(Integer, default=0)
    progress = Column(Integer, default=0, comment="0-100")
    # JSON of the latest metrics reported by the training service.
    metrics = Column(Text, nullable=True)
    # JSON list of per-epoch metrics.
    history = Column(Text, nullable=True)
    log_tail = Column(Text, nullable=True, comment="Last lines of the trainer output")
    # Row in the global yolo_model library created from the trained weights.
    output_model_id = Column(Integer, nullable=True)
    # Job id assigned by the training service, used to poll progress after a restart.
    external_job_id = Column(String(64), nullable=True)
    error_message = Column(Text, nullable=True)
    # Wall-clock time on the training service, reported while the job is polled.
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("user.id"), index=True)
    created_at = Column(DateTime(timezone=True), default=datetime.now)
    updated_at = Column(DateTime(timezone=True), default=datetime.now, onupdate=datetime.now)

    Index("idx_train_job_task_id_status", task_id, status)
