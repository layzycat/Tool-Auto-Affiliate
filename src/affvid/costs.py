"""Sổ chi phí dạng JSON Lines."""
from __future__ import annotations

from pathlib import Path

from affvid.models import CostEntry


class CostLedger:
    def __init__(self, path: Path, on_add=None):
        self.path = Path(path)
        self.on_add = on_add  # gọi ngay sau mỗi lần ghi (ví dụ đẩy vào kho SQLite)

    def add(self, entry: CostEntry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(entry.model_dump_json() + "\n")
        if self.on_add is not None:
            self.on_add(entry)

    def entries(self) -> list[CostEntry]:
        if not self.path.exists():
            return []
        return [CostEntry.model_validate_json(line)
                for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def total_vnd(self, run_id: str, item: str | None = None, *, usd_to_vnd: float) -> int:
        usd = sum(e.usd for e in self.entries()
                  if e.run_id == run_id and (item is None or e.item == item))
        return round(usd * usd_to_vnd)
