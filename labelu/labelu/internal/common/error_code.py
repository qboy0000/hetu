from enum import Enum

from loguru import logger
from fastapi.responses import JSONResponse, FileResponse
from fastapi import FastAPI, Request, status, HTTPException
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from labelu.internal.common.config import settings

import os
from importlib.resources import files

# common init error code
COMMON_INIT_CODE = 30000

# user init error code
USER_INIT_CODE = 40000

# task init error code
TASK_INIT_CODE = 50000

# export
EXPORT_INIT_CODE = 60000

UNEXPECTED_ERROR_CODE = 99999


class ErrorCode(Enum):
    """
    business error code
    """
    UNEXPECTED_ERROR = (
        UNEXPECTED_ERROR_CODE,
        "Internal Error",
    )

    # common init error code
    CODE_30000_SQL_ERROR = (
        COMMON_INIT_CODE,
        "Excute SQL Error",
    )
    CODE_30001_NO_PERMISSION = (
        COMMON_INIT_CODE + 1,
        "Forbidden, No permission",
    )
    CODE_30002_VALIDATION_ERROR = (
        COMMON_INIT_CODE + 2,
        "validation error for request",
    )
    CODE_30003_CLIENT_ERROR = (
        COMMON_INIT_CODE + 3,
        "Error request",
    )

    # user error code
    CODE_40000_USERNAME_OR_PASSWORD_INCORRECT = (
        USER_INIT_CODE,
        "Incorrect username or password",
    )
    CODE_40001_USERNAME_ALREADY_EXISTS = (
        USER_INIT_CODE + 1,
        "Username Already exists in the system",
    )
    CODE_40002_USER_NOT_FOUND = (USER_INIT_CODE + 2, "User not found")
    CODE_40003_CREDENTIAL_ERROR = (USER_INIT_CODE + 3, "Could not validate credentials")
    CODE_40004_NOT_AUTHENTICATED = (USER_INIT_CODE + 4, "Not authenticated")

    # task error code
    CODE_50000_TASK_ERROR = (TASK_INIT_CODE, "Internal Error")
    CODE_50001_TASK_FINISHED_ERROR = (TASK_INIT_CODE + 1, "Task is finished")
    CODE_50002_TASK_NOT_FOUND = (TASK_INIT_CODE + 2, "Task not found")
    CODE_50003_COLLABORATOR_ALREADY_EXISTS = (
        TASK_INIT_CODE + 3,
        "Collaborator already exists")

    CODE_50004_COLLABORATOR_NOT_FOUND = (
        TASK_INIT_CODE + 4,
        "Collaborator not found",
    )
    # task attachment error code
    CODE_51000_CREATE_ATTACHMENT_ERROR = (
        TASK_INIT_CODE + 1000,
        "Upload attachment error, save file failure",
    )
    CODE_51001_TASK_ATTACHMENT_NOT_FOUND = (
        TASK_INIT_CODE + 1001,
        "Attachment file not found",
    )

    CODE_51002_TASK_ATTACHMENT_ALREADY_EXISTS =(
        TASK_INIT_CODE + 1002,
        "Attachment file already exists",
    )
    # task sample error code
    CODE_55000_SAMPLE_LIST_PARAMETERS_ERROR = (
        TASK_INIT_CODE + 5000,
        "Paramenters error: 'after', 'before', 'page' only one must be Ture, page can be 0",
    )
    CODE_55001_SAMPLE_NOT_FOUND = (TASK_INIT_CODE + 5001, "Sample not found")
    CODE_55002_SAMPLE_FORMAT_ERROR = (
        TASK_INIT_CODE + 5002,
        "Sample result format error",
    )
    CODE_55002_SAMPLE_NAME_EXISTS = (
        TASK_INIT_CODE + 5003,
        "Sample name exists",
    )
    CODE_56000_AUTO_LABEL_DISABLED = (
        TASK_INIT_CODE + 6000,
        "AI annotation is not enabled. Set AI_AUTO_LABEL_ENABLED=true to activate",
    )
    CODE_56001_AUTO_LABEL_UNSUPPORTED_MEDIA = (
        TASK_INIT_CODE + 6001,
        "AI annotation only supports image tasks",
    )
    CODE_56002_AUTO_LABEL_NO_LABELS_CONFIGURED = (
        TASK_INIT_CODE + 6002,
        "No annotation tools with labels configured for AI annotation",
    )
    CODE_56003_AUTO_LABEL_MODEL_ERROR = (
        TASK_INIT_CODE + 6003,
        "AI model service request failed",
    )
    CODE_56004_AUTO_LABEL_NOT_CONFIGURED = (
        TASK_INIT_CODE + 6004,
        "AI model endpoint is not configured. Set AI_MODEL_ENDPOINT in settings",
    )
    CODE_56005_AUTO_LABEL_INVALID_RESPONSE = (
        TASK_INIT_CODE + 6005,
        "AI model returned an unsupported tool type in response",
    )
    CODE_56006_AUTO_LABEL_NO_SAMPLES = (
        TASK_INIT_CODE + 6006,
        "No unannotated samples found for batch auto-label",
    )
    # yolo model library error code
    CODE_57000_YOLO_MODEL_NOT_FOUND = (
        TASK_INIT_CODE + 7000,
        "YOLO model not found",
    )
    CODE_57001_YOLO_MODEL_INVALID_FORMAT = (
        TASK_INIT_CODE + 7001,
        "Unsupported YOLO model format",
    )
    CODE_57002_YOLO_MODEL_TOO_LARGE = (
        TASK_INIT_CODE + 7002,
        "YOLO model file is too large",
    )
    CODE_57003_YOLO_MODEL_UPLOAD_ERROR = (
        TASK_INIT_CODE + 7003,
        "Upload YOLO model error, save file failure",
    )
    CODE_57004_YOLO_MODEL_ALREADY_EXISTS = (
        TASK_INIT_CODE + 7004,
        "YOLO model already exists",
    )
    # model training error code
    CODE_58000_TRAIN_DISABLED = (
        TASK_INIT_CODE + 8000,
        "Model training is disabled",
    )
    CODE_58001_TRAIN_NOT_CONFIGURED = (
        TASK_INIT_CODE + 8001,
        "Training service is not configured",
    )
    CODE_58002_TRAIN_UNSUPPORTED_MEDIA = (
        TASK_INIT_CODE + 8002,
        "Model training only supports image tasks",
    )
    CODE_58003_TRAIN_NO_CLASSES = (
        TASK_INIT_CODE + 8003,
        "Task has no rectTool or polygonTool classes configured",
    )
    CODE_58004_TRAIN_NO_SAMPLES = (
        TASK_INIT_CODE + 8004,
        "No completed samples with usable annotations to train on",
    )
    CODE_58005_TRAIN_JOB_NOT_FOUND = (
        TASK_INIT_CODE + 8005,
        "Training job not found",
    )
    CODE_58006_TRAIN_JOB_RUNNING = (
        TASK_INIT_CODE + 8006,
        "A training job is already running for this task",
    )
    CODE_58007_TRAIN_SERVICE_ERROR = (
        TASK_INIT_CODE + 8007,
        "Training service request failed",
    )
    CODE_58008_TRAIN_JOB_NOT_CANCELLABLE = (
        TASK_INIT_CODE + 8008,
        "Training job is already finished",
    )
    CODE_58009_TRAIN_BASE_MODEL_INVALID = (
        TASK_INIT_CODE + 8009,
        "Base model must be a .pt weight file",
    )
    CODE_58010_VALIDATION_DISABLED = (
        TASK_INIT_CODE + 8010,
        "Model validation is disabled",
    )
    CODE_58011_VALIDATION_NOT_CONFIGURED = (
        TASK_INIT_CODE + 8011,
        "Validation service is not configured",
    )
    CODE_58012_VALIDATION_UNSUPPORTED_FORMAT = (
        TASK_INIT_CODE + 8012,
        "Model validation only supports .pt and .onnx weights",
    )
    CODE_58013_VALIDATION_SERVICE_ERROR = (
        TASK_INIT_CODE + 8013,
        "Validation service request failed",
    )
    CODE_58014_VALIDATION_INVALID_IMAGE = (
        TASK_INIT_CODE + 8014,
        "Invalid image for validation",
    )
    CODE_61000_NO_DATA = (
        EXPORT_INIT_CODE + 1000,
        "No data",
    )
    CODE_62000_S3_IMPORT_TOO_MANY = (
        EXPORT_INIT_CODE + 2000,
        "Too many files to import (max 10000)",
    )
    CODE_62001_S3_IMPORT_NO_MATCH = (
        EXPORT_INIT_CODE + 2001,
        "No matching files found under the specified prefix",
    )
    CODE_62002_S3_REQUEST_FAILED = (
        EXPORT_INIT_CODE + 2002,
        "Failed to connect to S3 storage service",
    )




def _public_error_message(default_message: str, exc: Exception) -> str:
    if settings.EXPOSE_INTERNAL_ERRORS:
        return str(exc)
    return default_message


def _request_context(request: Request) -> str:
    method = getattr(request, "method", "UNKNOWN")
    path = request.url.path if getattr(request, "url", None) else "UNKNOWN"
    return f"{method} {path}"


class LabelUException(HTTPException):
    def __init__(
        self, code: ErrorCode, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, message: str = None
    ):
        self.msg = message or code.value[1]
        self.code = code.value[0]
        super().__init__(status_code=status_code, detail=self.msg)


async def labelu_exception_handler(request: Request, exc: LabelUException):
    logger.warning("{} - {}", _request_context(request), exc)
    return JSONResponse(
        status_code=exc.status_code,
        content={"msg": exc.msg, "err_code": exc.code},
    )


# customize http exception
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    logger.warning("{} - {}", _request_context(request), exc)
    if (
        exc.status_code == status.HTTP_404_NOT_FOUND
        and not request.url.path.startswith(settings.API_V1_STR)
    ):
        return FileResponse(
            os.path.join(
                str(files('labelu.internal').joinpath('statics')),
                'index.html'
                ),
            status_code=200,
            headers={'Content-Type': 'text/html', 'Cache-Control': 'no-cache', 'Connection': 'keep-alive'}
            )
    elif exc.status_code == status.HTTP_403_FORBIDDEN:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "msg": str(exc.detail),
                "err_code": ErrorCode.CODE_40004_NOT_AUTHENTICATED.value[0],
            },
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "msg": str(exc.detail),
            "err_code": ErrorCode.CODE_30003_CLIENT_ERROR.value[0],
        },
    )


# only for sqlalchemy
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.opt(exception=exc).error("{} - sql exception", _request_context(request))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "msg": _public_error_message(ErrorCode.CODE_30000_SQL_ERROR.value[1], exc),
            "err_code": ErrorCode.CODE_30000_SQL_ERROR.value[0],
        },
    )


# for http request
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning("{} - validation error: {}", _request_context(request), exc.errors())
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "msg": ErrorCode.CODE_30002_VALIDATION_ERROR.value[1],
            "err_code": ErrorCode.CODE_30002_VALIDATION_ERROR.value[0],
            "errors": exc.errors(),
        },
    )

async def unexpected_exception_handler(request: Request, exc: Exception):
    logger.opt(exception=exc).error("{} - unexpected exception", _request_context(request))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "msg": _public_error_message(ErrorCode.UNEXPECTED_ERROR.value[1], exc),
            "err_code": ErrorCode.UNEXPECTED_ERROR.value[0],
        },
    )

def add_exception_handler(app: FastAPI):
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(LabelUException, labelu_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
    app.add_exception_handler(Exception, unexpected_exception_handler)
