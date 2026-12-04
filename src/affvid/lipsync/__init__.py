"""Chọn dịch vụ avatar nhép miệng theo tên."""
from __future__ import annotations

from affvid.config import Settings
from affvid.lipsync.base import LipsyncProvider
from affvid.tts.base import ProviderError


FREE_LIPSYNC = {"still"}


def get_lipsync(name: str, settings: Settings, **kwargs) -> LipsyncProvider:
    if settings.free_only and name not in FREE_LIPSYNC:
        raise ProviderError(f"{name}: dịch vụ trả phí, đang bật FREE_ONLY (dùng: {', '.join(sorted(FREE_LIPSYNC))})")
    if name == "still":
        from affvid.lipsync.still import StillLipsync
        return StillLipsync(**kwargs)
    if name == "fal":
        if not settings.fal_api_key:
            raise ProviderError("fal: thiếu FAL_API_KEY trong .env")
        from affvid.lipsync.fal import FalLipsync
        return FalLipsync(settings.fal_api_key, **kwargs)
    if name == "heygen":
        if not settings.heygen_api_key:
            raise ProviderError("heygen: thiếu HEYGEN_API_KEY trong .env")
        from affvid.lipsync.heygen import HeyGenLipsync
        return HeyGenLipsync(settings.heygen_api_key, **kwargs)
    raise ValueError(f"Không có dịch vụ avatar '{name}'")
