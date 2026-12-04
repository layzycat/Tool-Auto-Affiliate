"""Ảnh KOL cầm sản phẩm (ghép ảnh mặt + ảnh sản phẩm) qua fal.ai, có cache và đường lui."""
from __future__ import annotations

from pathlib import Path

import httpx
from PIL import Image

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.lipsync.base import download, poll
from affvid.lipsync.fal import _data_uri
from affvid.models import CostEntry, Product
from affvid.persona import Persona
from affvid.tts.base import ProviderError

# Model sửa ảnh nhận nhiều ảnh đầu vào. Xác nhận tên model, tham số và giá khi chạy thật.
HOLDING_MODEL = "fal-ai/nano-banana/edit"
USD_PER_IMAGE = 0.04  # CHƯA XÁC MINH

PROMPT = ("Người ở ảnh 1 cầm sản phẩm ở ảnh 2 ngang ngực, hướng sản phẩm về phía ống kính, nhìn thẳng ống kính, "
          "ảnh dọc 9:16, ánh sáng tự nhiên, nền đơn giản. Bắt buộc: giữ nguyên gương mặt, kiểu tóc của người ở ảnh 1; "
          "giữ đúng hình dáng, màu sắc, chi tiết của sản phẩm ở ảnh 2; không thêm chữ, logo hay sản phẩm khác. "
          "The person from image 1 holds the product from image 2 at chest height, keep the face identical, "
          "keep the product's exact shape and colors, no added text or logos, vertical 9:16 photo.")


def make_holding_image(persona: Persona, product: Product, settings: Settings, cache_dir: Path, ledger: CostLedger,
                       run_id: str, poll_interval: float = 3.0, timeout_s: float = 300.0) -> Path | None:
    """Trả đường dẫn ảnh, hoặc None nếu không tạo được (khi đó dùng ảnh mặt thường)."""
    cache_dir = Path(cache_dir)
    dst = cache_dir / f"{persona.id}_{product.slug}.png"
    if dst.exists():
        return dst
    if settings.free_only or not settings.fal_api_key:
        return None
    completed = False
    try:
        with httpx.Client(timeout=120, headers={"Authorization": f"Key {settings.fal_api_key}"}) as http:
            r = http.post(f"https://queue.fal.run/{HOLDING_MODEL}", json={
                "prompt": PROMPT, "image_urls": [_data_uri(persona.require_face()), _data_uri(product.images[0])],
                "num_images": 1, "output_format": "png"})
            if r.status_code >= 400:
                raise ProviderError(f"fal: ghép ảnh lỗi HTTP {r.status_code}")
            job = r.json()

            def check():
                s = http.get(job["status_url"]).json().get("status")
                if s == "COMPLETED":
                    return s
                if s not in ("IN_QUEUE", "IN_PROGRESS"):
                    raise ProviderError(f"fal: ghép ảnh lỗi, trạng thái {s}")
                return None

            poll("fal", check, poll_interval, timeout_s)
            completed = True
            url = http.get(job["response_url"]).json()["images"][0]["url"]
        cache_dir.mkdir(parents=True, exist_ok=True)
        download("fal", url, dst)
        with Image.open(dst) as im:  # chỉ cache khi đúng là ảnh
            im.verify()
        return dst
    except Exception:  # noqa: BLE001 - bước không bắt buộc: lỗi gì cũng quay về ảnh mặt thường
        dst.unlink(missing_ok=True)
        return None
    finally:
        if completed:
            ledger.add(CostEntry(run_id=run_id, item=f"holding:{persona.id}", provider="fal", units=1, unit="image",
                                 usd=USD_PER_IMAGE))
