import asyncio
import json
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
    stdout, stderr = await process.communicate()
    output = stderr if process.returncode else stdout
    return process.returncode or 0, output.decode("utf-8", errors="replace")


async def _probe_video(path: Path) -> tuple[Optional[str], bool]:
    code, output = await _run(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=codec_name:format=format_name",
            "-of", "json",
            str(path),
        ]
    )
    if code != 0:
        raise RuntimeError(f"ffprobe failed: {output.strip()[-1000:]}")
    info = json.loads(output)
    streams = info.get("streams", [])
    formats = info.get("format", {}).get("format_name", "").split(",")
    return streams[0].get("codec_name") if streams else None, "mp4" in formats


async def ensure_h264_video(
    path: Path, content_type: Optional[str] = None, filename: Optional[str] = None
) -> bool:
    """Normalize uploaded videos to H.264 MP4 in place.

    Returns True after remuxing or transcoding. Skips with a warning when ffmpeg or
    ffprobe is unavailable so uploads are never blocked by a missing binary.
    """
    if not is_video_file(path, content_type, filename):
        return False
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        logger.warning("ffmpeg/ffprobe not available, skip video transcoding: {}", path)
        return False

    codec, is_mp4 = await _probe_video(path)
    if codec is None or (codec == "h264" and is_mp4):
        return False

    video_options = ["-c:v", "copy"] if codec == "h264" else [
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", "veryfast", "-crf", "23",
    ]
    output_path = path.with_name(f"{path.name}.h264.mp4")
    try:
        code, stderr = await _run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(path),
                "-map", "0:v:0", "-map", "0:a?",
                *video_options,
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

    logger.info("Video normalized to H.264 MP4 (source codec={}): {}", codec, path)
    return True
