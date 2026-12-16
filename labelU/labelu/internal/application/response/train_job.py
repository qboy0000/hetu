from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class TrainJobResponse(BaseModel):
    id: int
    task_id: int
    # Only set by the cross-task listing, where the task is not implied by the URL.
    task_name: Optional[str] = None
    name: str
    base_model_id: Optional[int] = Field(default=None, description="Library model the training started from")
    task_mode: str = Field(description="detect or segment")
    status: str = Field(description="PENDING, RUNNING, COMPLETED, FAILED or CANCELLED")
    params: Optional[Dict[str, Any]] = Field(default=None, description="Hyper-parameters sent to the training service")
    classes: Optional[List[str]] = Field(default=None, description="Class names in class-id order")
    sample_count: int = 0
    train_count: int = 0
    val_count: int = 0
    epoch: int = 0
    total_epochs: int = 0
    progress: int = Field(default=0, description="0-100")
    metrics: Optional[Dict[str, Any]] = Field(default=None, description="Latest metrics reported by the training service")
    history: Optional[List[Dict[str, Any]]] = Field(default=None, description="Per-epoch metrics")
    log_tail: Optional[str] = Field(default=None, description="Last lines of the trainer output")
    started_at: Optional[datetime] = Field(default=None, description="When the training service started training")
    finished_at: Optional[datetime] = Field(default=None, description="When the job reached a terminal state")
    elapsed_seconds: Optional[float] = Field(default=None, description="Duration between started_at and finished_at")
    output_model_id: Optional[int] = Field(default=None, description="Library model created from the trained weights")
    error_message: Optional[str] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
