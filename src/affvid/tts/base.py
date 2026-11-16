"""Giao diện chung cho dịch vụ giọng đọc."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from affvid.costs import CostLedger
from affvid.models import AudioClip


class ProviderError(Exception):
    """Lỗi từ một dịch vụ bên ngoài (giọng đọc, avatar...)."""


class TTSProvider(Protocol):
    name: str

    def synthesize(self, text: str, out_path: Path, ledger: CostLedger, run_id: str, item: str,
                   voice: str | None = None) -> AudioClip: ...
