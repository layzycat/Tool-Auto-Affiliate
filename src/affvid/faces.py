"""Tạo ảnh gương mặt ứng viên (nhân vật hư cấu) cho KOL: qua fal.ai, hoặc trên máy bằng Z-Image Turbo (mflux).

Ví dụ:  uv run python -m affvid.faces linh --n 4
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import httpx

from affvid.config import Settings, load_settings
from affvid.costs import CostLedger
from affvid.lipsync.base import download, poll
from affvid.models import CostEntry
from affvid.persona import Persona, load_persona
from affvid.tts.base import ProviderError

# Model sinh ảnh chân dung. Xác nhận tên model và giá trên fal.ai khi chạy thật.
FACE_MODEL = "fal-ai/flux-pro/v1.1-ultra"
USD_PER_IMAGE = 0.06  # CHƯA XÁC MINH


def _prompt(p: Persona) -> str:
    return (f"Photorealistic vertical 9:16 portrait photo, looking straight at the camera, soft even lighting, "
            f"simple clean background, natural skin, head and shoulders. Subject: {p.look}. "
            "Nhân vật hư cấu, không giống bất kỳ người thật hay người nổi tiếng nào. "
            "Fictional person, must not resemble any real person or celebrity.")


def generate_face_candidates(persona: Persona, n: int, settings: Settings, out_dir: Path, ledger: CostLedger,
                             run_id: str, poll_interval: float = 3.0, timeout_s: float = 300.0,
                             runner=None) -> list[Path]:
    if settings.free_only or settings.face_provider == "local":
        return _faces_local(persona, n, settings, Path(out_dir), ledger, run_id, runner or _run)
    if not settings.fal_api_key:
        raise ProviderError("fal: thiếu FAL_API_KEY trong .env")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    with httpx.Client(timeout=120, headers={"Authorization": f"Key {settings.fal_api_key}"}) as http:
        for i in range(1, n + 1):
            r = http.post(f"https://queue.fal.run/{FACE_MODEL}",
                          json={"prompt": _prompt(persona), "aspect_ratio": "9:16", "seed": random.randrange(1, 2**31),
                                "num_images": 1, "output_format": "png"})
            if r.status_code >= 400:
                raise ProviderError(f"fal: tạo ảnh lỗi HTTP {r.status_code} {r.text[:200]}")
            job = r.json()

            def check(job=job):
                s = http.get(job["status_url"]).json().get("status")
                if s == "COMPLETED":
                    return s
                if s not in ("IN_QUEUE", "IN_PROGRESS"):
                    raise ProviderError(f"fal: job ảnh lỗi, trạng thái {s}")
                return None

            poll("fal", check, poll_interval, timeout_s)
            url = http.get(job["response_url"]).json()["images"][0]["url"]
            dst = out_dir / f"{persona.id}_cand_{run_id}_{i}.png"  # chạy lại không ghi đè
            download("fal", url, dst)
            ledger.add(CostEntry(run_id=run_id, item="face", provider="fal", units=1, unit="image", usd=USD_PER_IMAGE))
            files.append(dst)
    return files


def _run(cmd: list[str], env: dict) -> tuple[int, str]:
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r.returncode, (r.stderr or r.stdout)[-500:]


def _mflux_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    local = Path.home() / ".local" / "bin" / name
    if local.exists():
        return str(local)
    raise ProviderError(f"mflux: không tìm thấy {name}. Cài: uv tool install mflux")


def _faces_local(persona: Persona, n: int, settings: Settings, out_dir: Path, ledger: CostLedger, run_id: str,
                 runner) -> list[Path]:
    """Z-Image Turbo trên máy: một lần nạp model cho cả n ảnh (mỗi ảnh một seed)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    seeds = random.sample(range(1, 2**31), n)
    stem = f"{persona.id}_cand_{run_id}"
    hf_home = Path(settings.mflux_hf_home).absolute()
    env = {**os.environ, "HF_HOME": str(hf_home)}
    if (hf_home / "hub").is_dir():  # đã tải model: không kiểm tra mạng mỗi lần chạy
        env["HF_HUB_OFFLINE"] = "1"
    saved = Path(settings.mflux_model_path).absolute()
    model = ["--model", str(saved), "--base-model", "z-image-turbo"] if saved.is_dir() else ["-q", "8", "--low-ram"]
    cmd = [_mflux_bin(settings.mflux_tool), *model, "--steps", "9", "--seed", *map(str, seeds),
           "--width", "576", "--height", "1024", "--prompt", _prompt(persona), "--output", str(out_dir / f"{stem}.png")]
    code, log = runner(cmd, env)
    files = sorted(out_dir.glob(f"{stem}*.png"))
    if code != 0 or not files:
        raise ProviderError(f"mflux: tạo ảnh lỗi ({log})")
    for _ in files:
        ledger.add(CostEntry(run_id=run_id, item="face", provider="mflux", units=1, unit="image", usd=0))
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="affvid.faces", description="Tạo ảnh gương mặt ứng viên cho KOL")
    ap.add_argument("kol", help="id KOL, ví dụ linh hoặc minh")
    ap.add_argument("--n", type=int, default=4)
    a = ap.parse_args(argv)
    settings = load_settings()
    try:
        persona = load_persona(a.kol)
    except ValueError as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    out = Path(settings.output_dir) / "faces"
    run_id = "faces-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    files = generate_face_candidates(persona, a.n, settings, out, CostLedger(out / "costs.jsonl"), run_id)
    print("Đã tạo:\n" + "\n".join(f"  {f}" for f in files))
    print(f"Chọn 1 ảnh, đổi tên thành {persona.face}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
