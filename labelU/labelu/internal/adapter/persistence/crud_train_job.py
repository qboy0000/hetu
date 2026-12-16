import json
from typing import Any, List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from labelu.internal.domain.models.sample import SampleState, TaskSample
from labelu.internal.domain.models.task import Task
from labelu.internal.domain.models.train_job import ACTIVE_STATUSES, TrainJob
from labelu.internal.domain.models.user import User


def create(db: Session, job: TrainJob) -> TrainJob:
    db.add(job)
    db.flush()
    db.refresh(job)
    return job


def get(db: Session, job_id: int) -> Optional[TrainJob]:
    return db.query(TrainJob).filter(TrainJob.id == job_id).first()


def list_by_task(db: Session, task_id: int) -> List[TrainJob]:
    return db.query(TrainJob).filter(TrainJob.task_id == task_id).order_by(TrainJob.id.desc()).all()


def list_accessible(db: Session, user_id: int, limit: int = 200) -> List[Tuple[TrainJob, str]]:
    """Newest jobs of the tasks a user owns or collaborates on, with each task's name."""
    return (
        db.query(TrainJob, Task.name)
        .join(Task, Task.id == TrainJob.task_id)
        .filter(
            Task.deleted_at.is_(None),
            or_(Task.created_by == user_id, Task.collaborators.any(User.id == user_id)),
        )
        .order_by(TrainJob.id.desc())
        .limit(limit)
        .all()
    )


def get_active_by_task(db: Session, task_id: int) -> Optional[TrainJob]:
    """Return the pending/running job of a task, if any."""
    return (
        db.query(TrainJob)
        .filter(TrainJob.task_id == task_id, TrainJob.status.in_(ACTIVE_STATUSES))
        .order_by(TrainJob.id.desc())
        .first()
    )


def list_active(db: Session) -> List[TrainJob]:
    return db.query(TrainJob).filter(TrainJob.status.in_(ACTIVE_STATUSES)).all()


def update_if_active(db: Session, job_id: int, **fields: Any) -> Optional[TrainJob]:
    """Apply fields only while the job is still pending or running.

    The update is conditional so a concurrent cancel can never be overwritten
    by a late progress write from the worker thread. Returns the job as it is
    stored after the update, or None when the job does not exist.
    """
    values = {k: v for k, v in fields.items() if v is not None}
    db.query(TrainJob).filter(TrainJob.id == job_id, TrainJob.status.in_(ACTIVE_STATUSES)).update(
        values, synchronize_session=False
    )
    db.commit()
    return get(db, job_id)


def update_status(db: Session, job_id: int, status: str, **fields: Any) -> Optional[TrainJob]:
    """Move a job to `status` whatever its current state and store extra fields."""
    values = {k: v for k, v in fields.items() if v is not None}
    values["status"] = status
    db.query(TrainJob).filter(TrainJob.id == job_id).update(values, synchronize_session=False)
    db.commit()
    return get(db, job_id)


def list_done_samples(db: Session, task_id: int) -> List[TaskSample]:
    """Completed samples of a task with their attachment loaded in one query."""
    return (
        db.query(TaskSample)
        .options(joinedload(TaskSample.file))
        .filter(
            TaskSample.task_id == task_id,
            TaskSample.deleted_at.is_(None),
            TaskSample.state == SampleState.DONE.value,
        )
        .order_by(TaskSample.id.asc())
        .all()
)


def parse_json(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return fallback


def dump_json(value: Any) -> Optional[str]:
    return json.dumps(value, ensure_ascii=False) if value is not None else None
