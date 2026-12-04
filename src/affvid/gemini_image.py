"""Tạo và ghép ảnh bằng mô hình ảnh của Gemini (Nano Banana) qua google-genai.

Dùng cho ảnh mặt KOL và ảnh KOL cầm sản phẩm khi IMAGE_PROVIDER=gemini.
"""
from __future__ import annotations

from pathlib import Path

from affvid.tts.base import ProviderError

# Nano Banana 2. Có trong danh sách model của khóa hiện tại (11/2026).
IMAGE_MODEL = "gemini-3.1-flash-image"
USD_PER_IMAGE = 0.07  # CHƯA XÁC MINH: ước lượng thận trọng, đối chiếu hóa đơn Google khi chạy thật

_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def _reason(resp) -> str:
    fb = getattr(resp, "prompt_feedback", None)
    if fb is not None and getattr(fb, "block_reason", None):
        return str(fb.block_reason)
    cands = getattr(resp, "candidates", None) or []
    return str(getattr(cands[0], "finish_reason", "không rõ")) if cands else "không có kết quả"


class GeminiImage:
    """Bọc generate_content; `generate` cho phép test thay hàm gọi thật."""

    def __init__(self, api_key: str, model: str = IMAGE_MODEL, generate=None):
        self._client = None
        if generate is None:
            from google import genai
            # Giữ client sống: nếu chỉ giữ method của client tạm, client bị thu gom và đóng kết nối.
            self._client = genai.Client(api_key=api_key)
            generate = self._client.models.generate_content
        self._generate = generate
        self.model = model

    def create(self, prompt: str, images: list[Path] | tuple = (), aspect_ratio: str = "9:16") -> bytes:
        from google.genai import types
        parts = [types.Part.from_bytes(data=Path(p).read_bytes(), mime_type=_MIME.get(Path(p).suffix.lower(), "image/png"))
                 for p in images]
        cfg = types.GenerateContentConfig(response_modalities=["IMAGE"],
                                          image_config=types.ImageConfig(aspect_ratio=aspect_ratio))
        resp = self._generate(model=self.model, contents=[*parts, prompt], config=cfg)
        for cand in getattr(resp, "candidates", None) or []:
            content = getattr(cand, "content", None)
            for part in (getattr(content, "parts", None) or []):
                inline = getattr(part, "inline_data", None)
                if inline is not None and getattr(inline, "data", None):
                    return inline.data
        raise ProviderError(f"gemini: không trả về ảnh (lý do: {_reason(resp)})")


def save_png(data: bytes, dst: Path) -> Path:
    """Ghi ảnh ra PNG sau khi kiểm tra đúng là ảnh; ảnh định dạng khác được chuyển sang PNG."""
    import io

    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
    except Exception as e:  # noqa: BLE001 - mọi lỗi đọc ảnh đều là dữ liệu hỏng
        raise ProviderError("gemini: dữ liệu trả về không phải ảnh") from e
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if data.startswith(b"\x89PNG"):
        dst.write_bytes(data)
    else:
        with Image.open(io.BytesIO(data)) as im:
            im.save(dst, format="PNG")
    return dst
