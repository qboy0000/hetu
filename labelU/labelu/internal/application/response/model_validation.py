from typing import List, Optional

from pydantic import BaseModel


class ModelDetection(BaseModel):
    class_id: int
    label: str
    confidence: float
    # [x1, y1, x2, y2] in image pixels.
    bbox: List[float]
    # Segmentation outline in image pixels, when the model has masks.
    polygon: Optional[List[List[float]]] = None


class ModelValidationResponse(BaseModel):
    model_id: int
    model: str
    width: int
    height: int
    conf: float
    task: str
    detections: List[ModelDetection]
    elapsed_ms: int
