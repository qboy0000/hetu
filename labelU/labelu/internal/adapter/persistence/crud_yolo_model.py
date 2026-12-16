from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from labelu.internal.domain.models.yolo_model import YoloModel


def create(db: Session, model: YoloModel) -> YoloModel:
    db.add(model)
    db.flush()
    db.refresh(model)
    return model


def get(db: Session, model_id: int) -> Optional[YoloModel]:
    return (
        db.query(YoloModel)
        .filter(YoloModel.id == model_id, YoloModel.deleted_at.is_(None))
        .first()
    )


def get_by_path(db: Session, path: str) -> Optional[YoloModel]:
    return (
        db.query(YoloModel)
        .filter(YoloModel.path == path, YoloModel.deleted_at.is_(None))
        .first()
    )


def list_all(db: Session, page: int = 0, size: int = 100) -> Tuple[List[YoloModel], int]:
    query = db.query(YoloModel).filter(YoloModel.deleted_at.is_(None))
    total = query.count()
    items = query.order_by(YoloModel.id.desc()).offset(page * size).limit(size).all()
    return items, total


def latest_pt(db: Session) -> Optional[YoloModel]:
    """The most recently uploaded PyTorch weights, the only kind training can start from."""
    return (
        db.query(YoloModel)
        .filter(YoloModel.format == ".pt", YoloModel.deleted_at.is_(None))
        .order_by(YoloModel.id.desc())
        .first()
    )


def soft_delete(db: Session, db_obj: YoloModel) -> YoloModel:
    db_obj.deleted_at = datetime.now()
    db.flush()
    return db_obj
