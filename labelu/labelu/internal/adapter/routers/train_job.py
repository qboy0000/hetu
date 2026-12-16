from typing import List

from fastapi import APIRouter, Depends, Security, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from labelu.internal.common import db as db_module
from labelu.internal.common.security import security
from labelu.internal.domain.models.user import User
from labelu.internal.dependencies.user import get_current_user
from labelu.internal.application.command.train_job import CreateTrainJobCommand
from labelu.internal.application.response.base import OkResp
from labelu.internal.application.response.train_job import TrainJobResponse
from labelu.internal.application.service import train_job as service


router = APIRouter(prefix="/tasks", tags=["yolo-train"])
# The listing across all tasks is not nested under a task.
all_router = APIRouter(tags=["yolo-train"])


@all_router.get(
    "/trainings",
    response_model=OkResp[List[TrainJobResponse]],
    status_code=status.HTTP_200_OK,
)
async def list_all(
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """List the newest training jobs of all tasks the user may access."""
    data = service.list_all(db=db, current_user=current_user)
    return OkResp[List[TrainJobResponse]](data=data)


@router.post(
    "/{task_id}/trainings",
    response_model=OkResp[TrainJobResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create(
    task_id: int,
    cmd: CreateTrainJobCommand,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Start a YOLO training on the completed samples of a task.

    The job is prepared in the background: the dataset is built, submitted to the
    training service and polled until the weights land in the model library.
    """
    data = service.create(db=db, task_id=task_id, cmd=cmd, current_user=current_user)
    return OkResp[TrainJobResponse](data=data)


@router.get(
    "/{task_id}/trainings",
    response_model=OkResp[List[TrainJobResponse]],
    status_code=status.HTTP_200_OK,
)
async def list_by_task(
    task_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """List the training jobs of a task, newest first."""
    data = service.list_by_task(db=db, task_id=task_id, current_user=current_user)
    return OkResp[List[TrainJobResponse]](data=data)


@router.get(
    "/{task_id}/trainings/{job_id}",
    response_model=OkResp[TrainJobResponse],
    status_code=status.HTTP_200_OK,
)
async def get(
    task_id: int,
    job_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Get one training job with its latest progress and metrics."""
    data = service.get(db=db, task_id=task_id, job_id=job_id, current_user=current_user)
    return OkResp[TrainJobResponse](data=data)


@router.post(
    "/{task_id}/trainings/{job_id}/cancel",
    response_model=OkResp[TrainJobResponse],
    status_code=status.HTTP_200_OK,
)
async def cancel(
    task_id: int,
    job_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel a pending or running training job."""
    data = service.cancel(db=db, task_id=task_id, job_id=job_id, current_user=current_user)
    return OkResp[TrainJobResponse](data=data)
