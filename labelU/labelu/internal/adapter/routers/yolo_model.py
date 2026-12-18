from typing import List, Union

from fastapi import APIRouter, Depends, File, Form, Query, Security, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from labelu.internal.common import db as db_module
from labelu.internal.common.security import security
from labelu.internal.domain.models.user import User
from labelu.internal.dependencies.user import get_current_user
from labelu.internal.application.command.yolo_model import UpdateYoloModelCommand, UploadYoloModelCommand
from labelu.internal.application.response.base import CommonDataResp, MetaData, OkResp, OkRespWithMeta
from labelu.internal.application.response.model_validation import ModelValidationResponse
from labelu.internal.application.response.yolo_model import YoloModelResponse
from labelu.internal.application.service import model_validation as validation_service
from labelu.internal.application.service import yolo_model as service


router = APIRouter(prefix="/models", tags=["yolo-models"])


@router.post(
    "",
    response_model=OkResp[YoloModelResponse],
    status_code=status.HTTP_201_CREATED,
)
async def upload(
    file: UploadFile = File(...),
    name: Union[str, None] = Form(default=None, max_length=128),
    description: Union[str, None] = Form(default=None),
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a YOLO weight file into the global model library."""
    cmd = UploadYoloModelCommand(name=name, description=description, file=file)
    data = await service.create(db=db, cmd=cmd, current_user=current_user)
    return OkResp[YoloModelResponse](data=data)


@router.get(
    "",
    response_model=OkRespWithMeta[List[YoloModelResponse]],
    status_code=status.HTTP_200_OK,
)
async def list_all(
    page: int = Query(default=0, ge=0),
    size: int = Query(default=100, ge=1, le=500),
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """List models in the global library (any authenticated user)."""
    data, total = await service.list_all(db=db, page=page, size=size)
    return OkRespWithMeta[List[YoloModelResponse]](
        meta_data=MetaData(total=total, page=page, size=len(data)),
        data=data,
    )


@router.get(
    "/{model_id}",
    response_model=OkResp[YoloModelResponse],
    status_code=status.HTTP_200_OK,
)
async def get(
    model_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    data = service.get(db=db, model_id=model_id)
    return OkResp[YoloModelResponse](data=data)


@router.patch(
    "/{model_id}",
    response_model=OkResp[YoloModelResponse],
    status_code=status.HTTP_200_OK,
)
async def update(
    model_id: int,
    cmd: UpdateYoloModelCommand,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Update model name/description (Markdown). Only the uploader may edit it."""
    data = service.update(db=db, model_id=model_id, cmd=cmd, current_user=current_user)
    return OkResp[YoloModelResponse](data=data)


@router.post(
    "/{model_id}/predict",
    response_model=OkResp[ModelValidationResponse],
    status_code=status.HTTP_200_OK,
)
async def predict(
    model_id: int,
    image: UploadFile = File(...),
    conf: float = Form(0.25, ge=0.0, le=1.0),
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Run a library model on one uploaded image and return its detections."""
    data = await validation_service.predict(
        db=db, model_id=model_id, image=image, conf=conf, current_user=current_user
    )
    return OkResp[ModelValidationResponse](data=data)


@router.get(
    "/{model_id}/download",
    response_class=FileResponse,
    status_code=status.HTTP_200_OK,
)
async def download(
    model_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Download a model file. Local storage streams the file, S3 redirects."""
    data = await service.download(db=db, model_id=model_id)
    if data.get("redirect_url"):
        return RedirectResponse(
            url=data["redirect_url"], status_code=status.HTTP_307_TEMPORARY_REDIRECT
        )
    return FileResponse(path=data["local_path"], filename=data["filename"])


@router.delete(
    "/{model_id}",
    response_model=OkResp[CommonDataResp],
    status_code=status.HTTP_200_OK,
)
async def delete(
    model_id: int,
    authorization: HTTPAuthorizationCredentials = Security(security),
    db: Session = Depends(db_module.get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a model. Only the uploader may delete it."""
    await service.delete(db=db, model_id=model_id, current_user=current_user)
    return OkResp[CommonDataResp](data=CommonDataResp(ok=True))
