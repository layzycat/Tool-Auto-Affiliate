"""Tiện ích FFmpeg/ffprobe."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

_FULL = Path("/opt/homebrew/opt/ffmpeg-full/bin")


def _bin(name: str) -> str:
    if (_FULL / name).exists():
        return str(_FULL / name)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"Không tìm thấy {name}. Cài: brew install ffmpeg-full")
    return found


FFMPEG = _bin("ffmpeg")
FFPROBE = _bin("ffprobe")


def _probe(path: Path) -> dict:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def probe_duration(path: Path) -> float:
    return float(_probe(path)["format"]["duration"])


def probe_size(path: Path) -> tuple[int, int]:
    v = next(s for s in _probe(path)["streams"] if s["codec_type"] == "video")
    return int(v["width"]), int(v["height"])
