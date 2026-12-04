"""KorvaTTS — giọng đọc tiếng Việt miễn phí, chạy on-device bằng ONNX, không cần API key.

https://github.com/dogenthq/KorvaTTS — Apache-2.0 (code + weights), dùng được cho video
kiếm tiền. Lần chạy đầu tải weights (~419 MB) từ Hugging Face; chưa có voice cloning
nên tạm dùng giọng có sẵn gần nhất cho KOL. Chi phí biên 0đ, giữ FPT/ElevenLabs làm
dự phòng. Tốc độ thực đo trên CPU sandbox khoảng 2x thời lượng audio (README ghi
real-time factor < 1 trên CPU laptop — chưa đo trên Mac mini của Hà).
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from affvid.costs import CostLedger
from affvid.media import FFMPEG, probe_duration
from affvid.models import AudioClip, CostEntry
from affvid.tts.base import ProviderError

DEFAULT_VOICE = "khanh_vy"  # nữ miền Bắc; Minh dùng "hoang_nam" (xem kols/minh.toml)


class KorvaTTS:
    name = "korva"

    def __init__(self, total_steps: int = 32, speed: float = 1.05):
        self.total_steps, self.speed = total_steps, speed
        self._tts = None

    def _engine(self):
        if self._tts is None:
            try:
                from korvatts import TTS
            except ImportError as e:
                raise ProviderError("korva: chưa cài korvatts — chạy: pip install korvatts") from e
            self._tts = TTS()  # lần đầu tải weights từ Hugging Face
        return self._tts

    def synthesize(self, text: str, out_path: Path, ledger: CostLedger, run_id: str, item: str,
                   voice: str | None = None) -> AudioClip:
        tts = self._engine()
        wav, _duration = tts.synthesize(text, voice=voice or DEFAULT_VOICE, lang="vi",
                                        total_steps=self.total_steps, speed=self.speed)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            wav_path = Path(td) / "korva.wav"
            tts.save_audio(wav, str(wav_path))
            # Korva chỉ xuất WAV; prototype luôn truyền đường dẫn .mp3 nên chuyển qua FFmpeg.
            subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(wav_path), str(out_path)],
                           check=True)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name,
                             units=len(text), unit="chars", usd=0))
        return AudioClip(path=out_path, duration_s=probe_duration(out_path), words=None)
