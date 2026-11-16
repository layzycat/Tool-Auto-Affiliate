"""Giao diện chung cho dịch vụ avatar nhép miệng."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Protocol

import httpx

from affvid.costs import CostLedger
from affvid.models import VideoClip
from affvid.tts.base import ProviderError


class LipsyncProvider(Protocol):
    name: str

    def animate(self, face: Path, audio: Path, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> VideoClip: ...


def poll(name: str, check: Callable[[], str | None], interval: float, timeout_s: float) -> str:
    """Gọi check() cho đến khi nó trả kết quả (không None). Quá timeout_s thì báo lỗi."""
    deadline = time.monotonic() + timeout_s
    while True:
        result = check()
        if result is not None:
            return result
        if time.monotonic() >= deadline:
            raise ProviderError(f"{name}: quá thời gian chờ video")
        time.sleep(interval)


def download(name: str, url: str, out_path: Path) -> None:
    r = httpx.get(url, timeout=120, follow_redirects=True)
    if r.status_code >= 400:
        raise ProviderError(f"{name}: tải video lỗi HTTP {r.status_code}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(r.content)
