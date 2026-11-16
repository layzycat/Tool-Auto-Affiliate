"""HeyGen: ảnh chân dung (talking photo) + audio có sẵn -> video (https://docs.heygen.com)."""
from __future__ import annotations

from pathlib import Path

import httpx

from affvid.costs import CostLedger
from affvid.lipsync.base import download, poll
from affvid.media import probe_duration
from affvid.models import CostEntry, VideoClip
from affvid.tts.base import ProviderError

USD_PER_SECOND = 0.0167  # CHƯA XÁC MINH: ước tính, kiểm tra bảng giá API HeyGen


class HeyGenLipsync:
    name = "heygen"

    def __init__(self, api_key: str, poll_interval: float = 5.0, timeout_s: float = 900.0):
        self.api_key, self.poll_interval, self.timeout_s = api_key, poll_interval, timeout_s

    def _ok(self, r: httpx.Response, step: str) -> dict:
        if r.status_code >= 400:
            raise ProviderError(f"heygen: {step} lỗi HTTP {r.status_code} {r.text[:200]}")
        return r.json()["data"]

    def animate(self, face: Path, audio: Path, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> VideoClip:
        h = {"X-Api-Key": self.api_key}
        with httpx.Client(timeout=120, headers=h) as http:
            tp = self._ok(http.post("https://upload.heygen.com/v1/talking_photo", content=face.read_bytes(),
                                    headers={"Content-Type": "image/png"}), "upload ảnh")["talking_photo_id"]
            au = self._ok(http.post("https://upload.heygen.com/v1/asset", content=audio.read_bytes(),
                                    headers={"Content-Type": "audio/mpeg"}), "upload audio")
            vid = self._ok(http.post("https://api.heygen.com/v2/video/generate", json={
                "video_inputs": [{"character": {"type": "talking_photo", "talking_photo_id": tp},
                                  "voice": {"type": "audio", "audio_asset_id": au["id"]}}],
                "dimension": {"width": 1080, "height": 1920}}), "tạo video")["video_id"]

            def check():
                d = self._ok(http.get("https://api.heygen.com/v1/video_status.get", params={"video_id": vid}), "trạng thái")
                if d["status"] == "completed":
                    return d["video_url"]
                if d["status"] == "failed":
                    raise ProviderError(f"heygen: video lỗi {d.get('error')}")
                return None

            video_url = poll(self.name, check, self.poll_interval, self.timeout_s)
        download(self.name, video_url, out_path)
        dur = probe_duration(out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=dur, unit="s",
                             usd=dur * USD_PER_SECOND))
        return VideoClip(path=out_path, duration_s=dur)
