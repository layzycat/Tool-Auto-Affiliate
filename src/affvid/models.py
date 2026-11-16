"""Kiểu dữ liệu dùng chung."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pydantic import BaseModel

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


class Product(BaseModel):
    name: str
    price_vnd: int
    commission_pct: float
    highlights: list[str]
    affiliate_url: str
    images: list[Path]

    @classmethod
    def from_dir(cls, path: Path) -> "Product":
        path = Path(path).resolve()
        data = json.loads((path / "product.json").read_text(encoding="utf-8"))
        img_dir = path / "images"
        images = sorted(
            (p for p in img_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS),
            key=lambda p: p.name,
        ) if img_dir.is_dir() else []
        if not images:
            raise ValueError(f"Sản phẩm không có ảnh trong {img_dir}")
        return cls(**data, images=images)

    @property
    def slug(self) -> str:
        return hashlib.sha1((self.name + self.affiliate_url).encode("utf-8")).hexdigest()[:10]


class Script(BaseModel):
    hook: str
    body: str
    cta: str
    hook_style: str
    title_text: str
    kol: str = ""
    highlights: list[str] = []


class Word(BaseModel):
    text: str
    start: float
    end: float


class AudioClip(BaseModel):
    path: Path
    duration_s: float
    words: list[Word] | None = None


class VideoClip(BaseModel):
    path: Path
    duration_s: float


class CostEntry(BaseModel):
    run_id: str
    item: str
    provider: str
    units: float
    unit: str
    usd: float
