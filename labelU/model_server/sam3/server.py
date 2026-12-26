"""
LabelU Model Server — SAM 3 (Segment Anything with Concepts)

Uses Meta SAM 3 for unified open-vocabulary detection + segmentation.
Single model replaces GroundingDINO + SAM pipeline.

Implements the LabelU auto-label model API protocol:
  POST /  ->  { request_id, image_url, labels, constraints, prompt }
  Returns ->  { model, results: [{ toolName, label, result, score }], ... }

Quick start:
  pip install -r requirements.txt
  python server.py                        # default: 0.0.0.0:5000
  SAM3_DEVICE=cuda python server.py --port 5001
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import io
import os
import time
import logging
from typing import Any

import cv2
import httpx
import numpy as np
import torch
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from PIL import Image
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sam3-server")

app = FastAPI(title="LabelU SAM 3 Model Server")

# -- globals (set in main) ---------------------------------------------------
sam3_model = None
sam3_processor = None
device = "cpu"

MODEL_NAME = "sam3"


# -- request / response schemas ----------------------------------------------
class LabelItem(BaseModel):
    name: str
    display_name: str | None = None
    color: str | None = None
    tool: str


class Constraints(BaseModel):
    allowed_tools: list[str] = []
    max_results_per_label: int = 100
    filter_by_labels: bool = False


class PredictRequest(BaseModel):
    request_id: str = ""
    image_url: str
    task: dict[str, Any] = {}
    labels: list[LabelItem] = []
    constraints: Constraints = Field(default_factory=Constraints)
    prompt: str | None = None


class ResultItem(BaseModel):
    toolName: str
    label: str
    result: dict[str, Any]
    score: float | None = None


class PredictResponse(BaseModel):
    model: str = MODEL_NAME
    latency_ms: int = 0
    results: list[ResultItem] = []
    warning_message: str | None = None


# -- helpers ------------------------------------------------------------------
async def _download_image(url: str) -> Image.Image:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


def _bbox_to_rect(box: list[float] | torch.Tensor) -> dict[str, float]:
    """Convert [x1, y1, x2, y2] to {x, y, width, height}."""
    if isinstance(box, torch.Tensor):
        box = box.cpu().tolist()
    x1, y1, x2, y2 = box
    return {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1}


def _mask_to_polygon(mask: np.ndarray) -> list[dict[str, float]]:
    """Extract the largest contour as simplified polygon points."""
    if isinstance(mask, torch.Tensor):
        mask = mask.cpu().numpy()
    mask_uint8 = (mask > 0).astype(np.uint8)
    contours, _ = cv2.findContours(mask_uint8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    largest = max(contours, key=cv2.contourArea)
    epsilon = 0.005 * cv2.arcLength(largest, True)
    approx = cv2.approxPolyDP(largest, epsilon, True)
    return [{"x": float(pt[0][0]), "y": float(pt[0][1])} for pt in approx]


def _detect_and_segment(
    image: Image.Image,
    label: LabelItem,
    max_per_label: int,
) -> list[ResultItem]:
    """Run SAM 3 text-prompted detection + segmentation for a single label."""
    inference_state = sam3_processor.set_image(image)
    # Use the concept for inference, but preserve the LabelU ID in results.
    prompt = label.name.removeprefix("tag-").strip() or label.name
    with _Sam3CpuMode() if device == "cpu" else nullcontext():
        output = sam3_processor.set_text_prompt(
            state=inference_state,
            prompt=prompt,
        )

    masks = output.get("masks")       # [N, H, W]
    boxes = output.get("boxes")       # [N, 4] xyxy
    scores = output.get("scores")     # [N]

    if boxes is None or len(boxes) == 0:
        return []

    results: list[ResultItem] = []
    n = min(len(boxes), max_per_label)

    for i in range(n):
        score = round(float(scores[i]), 4) if scores is not None and i < len(scores) else None

        if label.tool == "polygonTool" and masks is not None and i < len(masks):
            points = _mask_to_polygon(masks[i])
            if len(points) >= 3:
                results.append(ResultItem(
                    toolName="polygonTool",
                    label=label.name,
                    result={"type": "line", "points": points},
                    score=score,
                ))
                continue

        # Default: bounding box
        results.append(ResultItem(
            toolName=label.tool,
            label=label.name,
            result=_bbox_to_rect(boxes[i]),
            score=score,
        ))

    return results


# -- main endpoint ------------------------------------------------------------
@app.post("/", response_model=PredictResponse)
async def predict(req: PredictRequest) -> PredictResponse:
    start = time.perf_counter()
    try:
        image = await _download_image(req.image_url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to download image: {exc}")

    allowed = set(req.constraints.allowed_tools) if req.constraints.allowed_tools else None
    max_per = req.constraints.max_results_per_label
    results: list[ResultItem] = []

    for lbl in req.labels:
        if allowed and lbl.tool not in allowed:
            continue
        label_results = _detect_and_segment(image, lbl, max_per)
        results.extend(label_results)

    latency = int((time.perf_counter() - start) * 1000)
    return PredictResponse(model=MODEL_NAME, latency_ms=latency, results=results)


@app.post("/video-frame", response_model=PredictResponse)
async def video_frame(request: Request, labels: str):
    names = [name.strip() for name in labels.split(",") if name.strip()]
    if not 1 <= len(names) <= 10 or len(labels) > 256:
        raise HTTPException(422, detail="Invalid video labels")
    image = Image.open(io.BytesIO(await request.body()), formats=["JPEG"]).convert("RGB")
    results = []
    for name in names:
        results.extend(_detect_and_segment(image, LabelItem(name=name, tool="rectTool"), 100))
    return PredictResponse(results=results)


@app.get("/health")
async def health():
    return {"status": "ok", "model": MODEL_NAME, "device": device}


class _Sam3CpuMode(torch.overrides.TorchFunctionMode):
    """Keep SAM3's positional caches and geometry tensors on CPU."""

    def __torch_function__(self, func, types, args=(), kwargs=None):
        if func is torch.Tensor.pin_memory:
            return args[0]
        kwargs = kwargs or {}
        if kwargs.get("device") == "cuda":
            kwargs = {**kwargs, "device": "cpu"}
        return func(*args, **kwargs)


def _build_image_model(device: str, **kwargs):
    from sam3.model_builder import build_sam3_image_model
    from sam3.model.vitdet import Mlp

    with _Sam3CpuMode() if device == "cpu" else nullcontext():
        model = build_sam3_image_model(device=device, **kwargs)

    # Keep float32 on CPU and CUDA (including V100): SAM3's fused projection
    # forces bfloat16 activations into the next float32 linear layer.
    for name, layer in list(model.named_modules()):
        if isinstance(layer, Mlp):
            mlp = torch.nn.Sequential(
                layer.fc1, layer.act, layer.drop1, layer.norm, layer.fc2, layer.drop2
            )
            model.set_submodule(name, mlp.eval())
    return model


def main():
    global sam3_model, sam3_processor, device, MODEL_NAME

    parser = argparse.ArgumentParser(description="LabelU SAM 3 Model Server")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", type=str, default="0.0.0.0")
    args = parser.parse_args()

    device = os.getenv("SAM3_DEVICE", "").strip().lower()
    if not device:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device not in {"cpu", "cuda"}:
        parser.error("SAM3_DEVICE must be 'cpu' or 'cuda'")

    from sam3.model.sam3_image_processor import Sam3Processor

    logger.info("Loading SAM 3 on %s ...", device)
    sam3_model = _build_image_model(
        device, checkpoint_path=os.getenv("SAM3_CHECKPOINT_PATH") or None
    )
    sam3_processor = Sam3Processor(sam3_model, device=device)
    MODEL_NAME = "sam3"
    logger.info("SAM 3 loaded.")

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
