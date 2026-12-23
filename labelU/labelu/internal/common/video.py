import asyncio
import os
import shutil
from pathlib import Path
from typing import Optional

from loguru import logger

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".ts", ".flv"}


def is_video_file(
    path: Path, content_type: Optional[str] = None, filename: Optional[str] = None
) -> bool:
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        return True
    if filename and Path(filename).suffix.lower() in VIDEO_EXTENSIONS:
        return True
    return bool(content_type and content_type.startswith("video/"))


async def _run(cmd: list[str]) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    return process.returncode or 0, stderr.decode("utf-8", errors="replace")


async def get_video_codec(path: Path) -> Optional[str]:
    code, output = await _run(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=codec_name",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if code != 0:
        raise RuntimeError(f"ffprobe failed: {output.strip()[-1000:]}")
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    return lines[0].lower() if lines else None


async def ensure_h264_video(
    path: Path, content_type: Optional[str] = None, filename: Optional[str] = None
) -> bool:
    """Check the codec of an uploaded video and transcode it to H.264 MP4 in place.

    Returns True when transcoding happened. Skips with a warning when ffmpeg or
    ffprobe is unavailable so uploads are never blocked by a missing binary.
    """
    if not is_video_file(path, content_type, filename):
        return False
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        logger.warning("ffmpeg/ffprobe not available, skip video transcoding: {}", path)
        return False

    codec = await get_video_codec(path)
    if codec is None or codec == "h264":
        return False

    output_path = path.with_name(f"{path.stem}.h264{path.suffix or '.mp4'}")
    try:
        code, stderr = await _run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(path),
                "-map", "0:v:0", "-map", "0:a?",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-movflags", "+faststart",
                str(output_path),
            ]
        )
        if code != 0 or not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(
                f"ffmpeg failed (source codec={codec}): {stderr.strip()[-1000:]}"
            )
        os.replace(output_path, path)
    finally:
        if output_path.exists():
            output_path.unlink()

    logger.info("Video transcoded from {} to h264: {}", codec, path)
    return True
