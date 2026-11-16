"""ElevenLabs Text-to-Speech (https://elevenlabs.io/docs/api-reference/text-to-speech/convert)."""
from __future__ import annotations

import base64
from pathlib import Path

import httpx

from affvid.costs import CostLedger
from affvid.media import probe_duration
from affvid.models import AudioClip, CostEntry
from affvid.timing import words_from_char_alignment
from affvid.tts.base import ProviderError

MODEL_ID = "eleven_v3"  # model hỗ trợ tiếng Việt; xác nhận lại khi chạy thật
# CHƯA XÁC MINH: ước tính theo bảng giá API ElevenLabs, kiểm tra lại.
USD_PER_1K_CHARS = 0.10


class ElevenLabsTTS:
    name = "elevenlabs"

    def __init__(self, api_key: str, voice_id: str):
        self.api_key, self.voice_id = api_key, voice_id

    def synthesize(self, text: str, out_path: Path, ledger: CostLedger, run_id: str, item: str,
                   voice: str | None = None) -> AudioClip:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice or self.voice_id}/with-timestamps"
        r = httpx.post(url, params={"output_format": "mp3_44100_128"}, timeout=120,
                       headers={"xi-api-key": self.api_key},
                       json={"text": text, "model_id": MODEL_ID, "language_code": "vi"})
        if r.status_code >= 400:
            raise ProviderError(f"elevenlabs: HTTP {r.status_code} {r.text[:200]}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=len(text), unit="chars",
                             usd=len(text) / 1000 * USD_PER_1K_CHARS))  # ghi ngay khi dịch vụ đã tính tiền
        try:
            data = r.json()
            out_path.write_bytes(base64.b64decode(data["audio_base64"]))
        except (KeyError, ValueError, TypeError) as e:
            raise ProviderError(f"elevenlabs: phản hồi không như mong đợi {r.text[:200]}") from e
        al = data.get("alignment") or {}
        words = words_from_char_alignment(al.get("characters", []), al.get("character_start_times_seconds", []),
                                          al.get("character_end_times_seconds", [])) or None
        return AudioClip(path=out_path, duration_s=probe_duration(out_path), words=words)
