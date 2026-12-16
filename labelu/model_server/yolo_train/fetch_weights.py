"""Pre-download the official base weights into the image.

GitHub is slow or unreachable from some networks, so a few small models are
baked in at build time and tried through a mirror first. Larger models are
still downloaded by ultralytics on first use.
"""
import shutil
import sys
import urllib.request
from pathlib import Path

TARGET = Path(sys.argv[1])
# (file name, release tag) on the github.com/ultralytics/assets repo.
WEIGHTS = (
    ("yolo11n.pt", "v8.3.0"),
    ("yolo11n-seg.pt", "v8.3.0"),
    ("yolo11s.pt", "v8.3.0"),
    ("yolo11s-seg.pt", "v8.3.0"),
    ("yolov8n.pt", "v0.0.0"),
    ("yolov8n-seg.pt", "v0.0.0"),
)
MIRRORS = (
    "https://gh-proxy.com/https://github.com/ultralytics/assets/releases/download/{tag}/{name}",
    "https://github.com/ultralytics/assets/releases/download/{tag}/{name}",
)
MIN_BYTES = 1_000_000


def fetch(name: str, tag: str) -> bool:
    target = TARGET / name
    for template in MIRRORS:
        url = template.format(tag=tag, name=name)
        try:
            with urllib.request.urlopen(url, timeout=60) as response, target.open("wb") as out_file:
                shutil.copyfileobj(response, out_file)
        except Exception as exc:  # noqa: BLE001 - any failure falls through to the next mirror
            print(f"[weights] {url} failed: {exc}", flush=True)
            target.unlink(missing_ok=True)
            continue
        if target.stat().st_size >= MIN_BYTES:
            print(f"[weights] {name} <- {url} ({target.stat().st_size} bytes)", flush=True)
            return True
        target.unlink(missing_ok=True)
    return False


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    missing = [name for name, tag in WEIGHTS if not fetch(name, tag)]
    # The default base model must exist; the others are conveniences.
    if any(name.startswith("yolo11n") for name in missing):
        sys.exit(f"required weights could not be downloaded: {missing}")
    if missing:
        print(f"[weights] skipped (will download at runtime): {missing}", flush=True)


if __name__ == "__main__":
    main()
