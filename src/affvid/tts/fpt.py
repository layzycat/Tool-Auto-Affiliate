"""FPT.AI Text-to-Speech v5 (https://docs.fpt.ai/docs/en/speech/api/text-to-speech)."""
from __future__ import annotations

import time
from pathlib import Path

import httpx

from affvid.costs import CostLedger
from affvid.media import probe_duration
from affvid.models import AudioClip, CostEntry
from affvid.tts.base import ProviderError

URL = "https://api.fpt.ai/hmi/tts/v5"
VOICE = "banmai"  # nữ miền Bắc
# CHƯA XÁC MINH: ước tính theo bảng giá FPT.AI, kiểm tra lại trên console trước khi tin số liệu.
USD_PER_1K_CHARS = 0.008


class FptTTS:
    name = "fpt"

    def __init__(self, api_key: str, poll_interval: float = 2.0, timeout_s: float = 60.0):
        self.api_key, self.poll_interval, self.timeout_s = api_key, poll_interval, timeout_s

    def synthesize(self, text: str, out_path: Path, ledger: CostLedger, run_id: str, item: str,
                   voice: str | None = None) -> AudioClip:
        headers = {"api-key": self.api_key, "api_key": self.api_key, "voice": voice or VOICE, "speed": ""}
        with httpx.Client(timeout=30) as http:
            r = http.post(URL, content=text.encode("utf-8"), headers=headers)
            if r.status_code >= 400 or r.json().get("error", 0) != 0:
                raise ProviderError(f"fpt: HTTP {r.status_code} {r.text[:200]}")
            audio_url = r.json()["async"]
            deadline = time.monotonic() + self.timeout_s
            while True:
                a = http.get(audio_url)
                if a.status_code == 200 and a.content:
                    break
                if time.monotonic() > deadline:
                    raise ProviderError("fpt: quá thời gian chờ file audio")
                time.sleep(self.poll_interval)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(a.content)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=len(text), unit="chars",
                             usd=len(text) / 1000 * USD_PER_1K_CHARS))
        return AudioClip(path=out_path, duration_s=probe_duration(out_path))
