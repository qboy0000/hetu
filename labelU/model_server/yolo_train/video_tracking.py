"""Track detections on sampled frames, keeping ByteTrack state local to one video."""

import math
import os
import threading
from types import SimpleNamespace

import cv2
import numpy as np
import requests
from fastapi import HTTPException
from ultralytics import YOLO
from ultralytics.engine.results import Boxes
from ultralytics.trackers.byte_tracker import BYTETracker


# ByteTrack resets a process-wide track ID counter on construction.
_tracking_lock = threading.Lock()
_sam_url = os.getenv("VIDEO_SAM3_ENDPOINT", "http://sam3:5000/video-frame")


def _sam_boxes(client, image, names):
    ok, jpeg = cv2.imencode(".jpg", image)
    if not ok:
        raise HTTPException(422, detail="Cannot encode video frame")
    response = client.post(
        _sam_url, params={"labels": ",".join(names)}, data=jpeg.tobytes(),
        headers={"Content-Type": "image/jpeg"}, timeout=120,
    )
    response.raise_for_status()
    rows = []
    for item in response.json()["results"]:
        box = item["result"]
        x, y = box["x"], box["y"]
        rows.append([x, y, x + box["width"], y + box["height"], item["score"], names.index(item["label"])])
    return Boxes(np.asarray(rows, dtype=np.float32).reshape(-1, 6), image.shape[:2])


def track(path, detector, stride, labels, weights):
    requested = list(dict.fromkeys(s.strip().casefold() for s in labels.split(",") if s.strip()))
    if detector == "sam3" and not 1 <= len(requested) <= 10:
        raise HTTPException(422, detail="SAM3 requires 1–10 English object names")
    with _tracking_lock, requests.Session() as client:
        model = YOLO(str(weights)) if detector == "yolo" else None
        if model is not None and model.task not in ("detect", "segment"):
            raise HTTPException(422, detail="Choose a YOLO detection or segmentation model")
        names = model.names if model is not None else requested
        classes = None
        if model is not None and requested:
            normalized = {i: name.strip().casefold() for i, name in names.items()}
            if not set(requested).issubset(normalized.values()):
                raise HTTPException(422, detail="Unknown class for the selected YOLO model")
            classes = [i for i, name in normalized.items() if name in requested]
        tracker = BYTETracker(SimpleNamespace(
            track_high_thresh=0.25, track_low_thresh=0.1, new_track_thresh=0.25,
            track_buffer=10, match_thresh=0.8, fuse_score=True,
        ))
        capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        tracks = {}
        count = frame = 0
        try:
            fps = capture.get(cv2.CAP_PROP_FPS)
            if not capture.isOpened() or not math.isfinite(fps) or fps <= 0:
                raise HTTPException(422, detail="Cannot decode video or read frame rate")
            while capture.grab():
                index = frame
                frame += 1
                if index % stride:
                    continue
                ok, image = capture.retrieve()
                if not ok:
                    raise HTTPException(422, detail="Cannot decode video frame")
                height, width = image.shape[:2]
                if model is None:
                    boxes = _sam_boxes(client, image, names)
                else:
                    result = model.predict(image, classes=classes, conf=0.1, verbose=False)[0]
                    boxes = result.boxes.cpu().numpy()
                for row in tracker.update(boxes):
                    x1, y1, x2, y2, tid, score, cls = row[:7]
                    left, top = max(0, float(x1) / width), max(0, float(y1) / height)
                    right, bottom = min(1, float(x2) / width), min(1, float(y2) / height)
                    if right <= left or bottom <= top:
                        continue
                    item = tracks.setdefault(int(tid), {"id": int(tid), "label": names[int(cls)], "boxes": []})
                    coords = [left, top, right - left, bottom - top, float(score)]
                    item["boxes"].append([index, *(round(v, 5) for v in coords)])
                    count += 1
                    if count > 100_000:
                        raise HTTPException(422, detail="Too many detections. Increase the frame interval.")
            if not frame:
                raise HTTPException(422, detail="No readable frames")
        finally:
            capture.release()
        return {"fps": fps, "stride": stride, "result": list(tracks.values())}
