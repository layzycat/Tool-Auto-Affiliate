"""Avatar nhép miệng qua hàng đợi fal.ai (https://docs.fal.ai/model-apis/model-endpoints/queue)."""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

import httpx

from affvid.costs import CostLedger
from affvid.lipsync.base import download, poll
from affvid.media import probe_duration
from affvid.models import CostEntry, VideoClip
from affvid.tts.base import ProviderError

# Model ảnh + audio -> video nói. Xác nhận tên model và giá trên fal.ai khi chạy thật.
FAL_MODEL = "fal-ai/kling-video/ai-avatar/v2/standard"
USD_PER_SECOND = 0.0562  # CHƯA XÁC MINH


def _data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


class FalLipsync:
    name = "fal"

    def __init__(self, api_key: str, poll_interval: float = 5.0, timeout_s: float = 900.0):
        self.api_key, self.poll_interval, self.timeout_s = api_key, poll_interval, timeout_s

    def animate(self, face: Path, audio: Path, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> VideoClip:
        h = {"Authorization": f"Key {self.api_key}"}
        with httpx.Client(timeout=120, headers=h) as http:
            r = http.post(f"https://queue.fal.run/{FAL_MODEL}",
                          json={"image_url": _data_uri(face), "audio_url": _data_uri(audio)})
            if r.status_code >= 400:
                raise ProviderError(f"fal: gửi job lỗi HTTP {r.status_code} {r.text[:200]}")
            job = r.json()

            def check():
                s = http.get(job["status_url"]).json().get("status")
                if s == "COMPLETED":
                    return s
                if s not in ("IN_QUEUE", "IN_PROGRESS"):
                    raise ProviderError(f"fal: job lỗi, trạng thái {s}")
                return None

            poll(self.name, check, self.poll_interval, self.timeout_s)
            video_url = http.get(job["response_url"]).json()["video"]["url"]
        download(self.name, video_url, out_path)
        dur = probe_duration(out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=dur, unit="s",
                             usd=dur * USD_PER_SECOND))
        return VideoClip(path=out_path, duration_s=dur)
