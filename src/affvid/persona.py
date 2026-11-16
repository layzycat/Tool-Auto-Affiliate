"""Hồ sơ nhân vật KOL AI (đọc từ kols/<id>.toml)."""
from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

KOL_DIR = Path(__file__).resolve().parents[2] / "kols"


class Persona(BaseModel):
    id: str
    name: str
    age: int
    gender: Literal["nu", "nam"]
    personality: str
    self_ref: str
    audience_ref: str
    catchphrase: str
    voice_desc: str
    categories: list[str]
    look: str
    face: Path
    voices: dict[str, str]

    def require_face(self) -> Path:
        if not self.face.exists():
            raise FileNotFoundError(
                f"Chưa có ảnh gương mặt của {self.name}: {self.face}. "
                f"Chạy: uv run python -m affvid.faces {self.id}")
        return self.face


def load_persona(kol_id: str, kol_dir: Path = KOL_DIR) -> Persona:
    path = Path(kol_dir) / f"{kol_id}.toml"
    if not path.exists():
        raise ValueError(f"Không có KOL '{kol_id}' (thiếu {path})")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    data["face"] = (Path(kol_dir) / data["face"]).resolve()
    return Persona(**data)


def load_all(kol_dir: Path = KOL_DIR) -> list[Persona]:
    return [load_persona(p.stem, kol_dir) for p in sorted(Path(kol_dir).glob("*.toml"))]
