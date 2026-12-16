import os
from pathlib import Path

from loguru import logger
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from labelu.internal.common.io import get_data_dir


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    SCHEME: str = "http"
    HOST: str = "localhost"
    PORT: str = "8000"
    API_V1_STR: str = "/api/v1"
    MEDIA_HOST: str = f"{SCHEME}://{HOST}:{PORT}"

    BASE_DATA_DIR: str = get_data_dir()
    MEDIA_ROOT: Path = Path(BASE_DATA_DIR).joinpath("media")
    UPLOAD_DIR: str = "upload"
    EXPORT_DIR: str = "export"
    UPLOAD_FILE_MAX_SIZE: int = 200_000_000  # ~200MB
    THUMBNAIL_HEIGH_PIXEL: int = 120
    STORAGE_BACKEND: str = "local"
    # Global YOLO model library. Weight files are much larger than images, so
    # they get their own size cap and storage prefix.
    YOLO_MODEL_DIR: str = "models/yolo"
    YOLO_MODEL_MAX_SIZE: int = 2_000_000_000  # ~2GB
    YOLO_MODEL_FORMATS: str = ".pt,.onnx,.pth,.engine"

    # Model training. Training itself runs in a separate HTTP service (see
    # model_server/yolo_train); labelu only builds the dataset, submits the job
    # and polls its progress.
    YOLO_TRAIN_ENABLED: bool = False
    YOLO_TRAIN_ENDPOINT: str = ""  # e.g. http://yolo-train:8080
    YOLO_TRAIN_POLL_SECONDS: float = 2.0
    YOLO_TRAIN_TIMEOUT_SECONDS: int = 300
    # Uploading a dataset or fetching weights moves much more data than a
    # status call, so those requests get a longer timeout.
    YOLO_TRAIN_TRANSFER_TIMEOUT_SECONDS: int = 1800
    YOLO_TRAIN_VAL_RATIO: float = 0.2
    YOLO_TRAIN_MIN_SAMPLES: int = 2
    YOLO_TRAIN_HISTORY_LIMIT: int = 2000
    # Start a training job by itself when a task becomes FINISHED, i.e. when its
    # last sample is annotated or skipped. The job uses the default parameters
    # of CreateTrainJobCommand (yolo11n, 50 epochs, ...).
    YOLO_TRAIN_AUTO_ON_FINISH_ENABLED: bool = False

    S3_ENDPOINT: str = ""
    S3_REGION: str = ""
    S3_BUCKET: str = ""
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""
    S3_PUBLIC_BASE_URL: str = ""
    S3_PRESIGN_EXPIRE_SECONDS: int = 3600
    S3_PATH_STYLE: bool = False
    S3_USE_SSL: bool = True

    # Allow user-configured data-source S3 endpoints to point at private
    # networks (RFC1918 / ULA / loopback). Enabled by default for on-prem
    # deployments that use an internal MinIO/S3-compatible store. Even when
    # enabled, link-local (cloud metadata 169.254.0.0/16), multicast,
    # reserved and unspecified addresses are always rejected. Set to false to
    # restrict data-source endpoints to public hosts only (strict SSRF mode).
    ALLOW_PRIVATE_S3_ENDPOINT: bool = True

    AI_AUTO_LABEL_ENABLED: bool = False
    AI_PROVIDER: str = "local_http"
    AI_MODEL_ENDPOINT: str = ""
    AI_MODEL_TIMEOUT_SECONDS: int = 300
    AI_MODEL_NAME: str = ""
    AI_IMAGE_URL_EXPIRE_SECONDS: int = 300

    DATABASE_URL: str = Field(
        # default="mysql://labelu:labelupass@localhost/labeludb",
        default=f"sqlite:///{BASE_DATA_DIR}/labelu.sqlite",
        description="Database connection URL. Supports SQLite and MySQL."
    )
    # or using MySQL DATABASE_URL=mysql://labelu:labelupass@localhost/labeludb

    PASSWORD_SECRET_KEY: str = Field(
        default="",
        description="JWT secret key. Generate with: openssl rand -hex 32. MUST be set in production."
    )

    TOKEN_GENERATE_ALGORITHM: str = "HS256"
    TOKEN_ACCESS_EXPIRE_MINUTES: int = 30
    # Sliding refresh: when an authenticated request arrives with a token whose
    # remaining lifetime is below this many minutes, a freshly issued token is
    # returned via the `X-New-Token` response header so active users never get
    # logged out. Should be smaller than TOKEN_ACCESS_EXPIRE_MINUTES.
    TOKEN_REFRESH_THRESHOLD_MINUTES: int = 15
    TOKEN_TYPE: str = "Bearer"
    EXPOSE_INTERNAL_ERRORS: bool = False

    @property
    def need_migration_to_mysql(self) -> bool:
        sqlite_path = Path(self.BASE_DATA_DIR) / "labelu.sqlite"
        return (
            self.DATABASE_URL.startswith('mysql') and 
            sqlite_path.exists()
        )



settings = Settings()
os.makedirs(settings.MEDIA_ROOT, exist_ok=True)
logger.info("Database and media directory: {}", settings.BASE_DATA_DIR)
