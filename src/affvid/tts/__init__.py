"""Chọn dịch vụ giọng đọc theo tên."""
from __future__ import annotations

from affvid.config import Settings
from affvid.tts.base import ProviderError, TTSProvider


FREE_TTS = {"korva"}


def get_tts(name: str, settings: Settings, **kwargs) -> TTSProvider:
    if settings.free_only and name not in FREE_TTS:
        raise ProviderError(f"{name}: dịch vụ trả phí, đang bật FREE_ONLY (dùng: {', '.join(sorted(FREE_TTS))})")
    if name == "fpt":
        if not settings.fpt_api_key:
            raise ProviderError("fpt: thiếu FPT_API_KEY trong .env")
        from affvid.tts.fpt import FptTTS
        return FptTTS(settings.fpt_api_key, **kwargs)
    if name == "elevenlabs":
        if not settings.elevenlabs_api_key:
            raise ProviderError("elevenlabs: thiếu ELEVENLABS_API_KEY trong .env")
        if not settings.elevenlabs_voice_id:
            raise ProviderError("elevenlabs: thiếu ELEVENLABS_VOICE_ID")
        from affvid.tts.elevenlabs import ElevenLabsTTS
        return ElevenLabsTTS(settings.elevenlabs_api_key, settings.elevenlabs_voice_id, **kwargs)
    if name == "korva":
        from affvid.tts.korva import KorvaTTS
        return KorvaTTS(**kwargs)
    raise ValueError(f"Không có dịch vụ giọng đọc '{name}'")
