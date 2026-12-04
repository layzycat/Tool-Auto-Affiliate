"""Avatar miễn phí: ảnh mặt tĩnh, zoom chậm, ghép giọng đọc. Không nhép miệng, chạy bằng FFmpeg trên máy."""
from __future__ import annotations

import subprocess
from pathlib import Path

from affvid.costs import CostLedger
from affvid.media import FFMPEG, probe_duration
from affvid.models import CostEntry, VideoClip
from affvid.tts.base import ProviderError

W, H, FPS = 1080, 1920, 30


class StillLipsync:
    name = "still"

    def __init__(self, zoom_per_frame: float = 0.0006, max_zoom: float = 1.12):
        self.zoom_per_frame, self.max_zoom = zoom_per_frame, max_zoom

    def animate(self, face: Path, audio: Path, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> VideoClip:
        dur = probe_duration(audio)
        frames = max(1, round(dur * FPS))
        # Phóng ảnh lên gấp đôi trước khi zoompan để chuyển động mượt, không bị rung.
        vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
              f"zoompan=z='min(zoom+{self.zoom_per_frame},{self.max_zoom})':d={frames}"
              f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},format=yuv420p")
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([FFMPEG, "-y", "-v", "error", "-loop", "1", "-i", str(face), "-i", str(audio),
                            "-vf", vf, "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
                            "-c:a", "aac", "-shortest", str(out_path)], capture_output=True, text=True)
        if r.returncode != 0:
            raise ProviderError(f"still: tạo video lỗi ({r.stderr[-300:]})")
        out_dur = probe_duration(out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=out_dur, unit="s", usd=0))
        return VideoClip(path=out_path, duration_s=out_dur)
