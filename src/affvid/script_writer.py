"""Viết kịch bản video bằng Claude."""
from __future__ import annotations

import re

from pydantic import BaseModel

from affvid.costs import CostLedger
from affvid.models import CostEntry, Product, Script

MODEL = "claude-opus-5-5"
# USD / 1M token (input, output). Model dự phòng tính theo giá Opus 5.5.
PRICES = {"claude-opus-5-5": (4.0, 20.0)}

HOOK_STYLES = {
    "gia_soc": "Mở đầu bằng mức giá gây bất ngờ so với công dụng.",
    "van_de_giai_phap": "Mở đầu bằng một vấn đề quen thuộc hằng ngày mà sản phẩm giải quyết.",
    "so_sanh": "Mở đầu bằng so sánh với cách làm cũ hoặc sản phẩm đắt tiền hơn.",
}

SYSTEM = """Bạn viết kịch bản video ngắn (TikTok/Reels, dọc) review sản phẩm Shopee cho người Việt.
Người nói là một bạn trẻ "săn deal", giọng tự nhiên, thân thiện, xưng "mình", gọi người xem là "mọi người".

Quy tắc bắt buộc:
- hook: câu mở đầu đọc trong 5-8 giây (15-25 từ), phải khiến người xem dừng lướt.
- body: giới thiệu điểm nổi bật, cụ thể, dễ hiểu.
- cta: 3-5 giây (8-15 từ), mời bấm link ở bình luận.
- Tổng hook + body + cta khoảng 60-110 từ (video 20-40 giây).
- Trong hook, body, cta: MỌI con số phải viết bằng chữ tiếng Việt (ví dụ "một trăm chín mươi chín nghìn đồng", "mười hai phần trăm"). Không dùng chữ số.
- title_text: tiêu đề chữ to trên video, tối đa 40 ký tự, được dùng chữ số.
- Chỉ dùng thông tin được cung cấp. Không bịa công dụng, không hứa hẹn quá mức."""

_DIGIT = re.compile(r"\d")
TITLE_MAX = 40


class ScriptDraft(BaseModel):
    hook: str
    body: str
    cta: str
    title_text: str


class ScriptError(Exception):
    pass


def _prompt(product: Product, hook_style: str) -> str:
    hl = "\n".join(f"- {h}" for h in product.highlights)
    price = f"{product.price_vnd:,}".replace(",", ".")
    return (f"Sản phẩm: {product.name}\nGiá: {price}đ\n"
            f"Điểm nổi bật:\n{hl}\n\nKiểu mở đầu: {HOOK_STYLES[hook_style]}")


def write_script(product: Product, hook_style: str, client, ledger: CostLedger, run_id: str) -> Script:
    if hook_style not in HOOK_STYLES:
        raise ValueError(f"Kiểu mở đầu không hợp lệ: {hook_style}. Chọn: {list(HOOK_STYLES)}")
    messages = [{"role": "user", "content": _prompt(product, hook_style)}]
    for attempt in range(2):
        resp = client.beta.messages.parse(
            model=MODEL, max_tokens=4000, system=SYSTEM, messages=messages,
            output_format=ScriptDraft, output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        pin, pout = PRICES.get(resp.model, PRICES[MODEL])
        ledger.add(CostEntry(run_id=run_id, item="script", provider="anthropic",
                             units=resp.usage.input_tokens + resp.usage.output_tokens, unit="tokens",
                             usd=resp.usage.input_tokens * pin / 1e6 + resp.usage.output_tokens * pout / 1e6))
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ScriptError(f"Claude không trả kịch bản (stop_reason={resp.stop_reason})")
        d: ScriptDraft = resp.parsed_output
        problems = _problems(d)
        if not problems:
            return Script(hook=d.hook, body=d.body, cta=d.cta, hook_style=hook_style, title_text=d.title_text)
        messages = messages + [
            {"role": "assistant", "content": d.model_dump_json()},
            {"role": "user", "content": "Viết lại, sửa các lỗi sau: " + "; ".join(problems)},
        ]
    raise ScriptError("Kịch bản vẫn sai sau khi thử lại: " + "; ".join(problems))


def _problems(d: ScriptDraft) -> list[str]:
    out = []
    if any(_DIGIT.search(t) for t in (d.hook, d.body, d.cta)):
        out.append("còn chữ số trong hook/body/cta, mọi con số phải viết bằng chữ")
    if len(d.title_text) > TITLE_MAX:
        out.append(f"title_text dài {len(d.title_text)} ký tự, tối đa {TITLE_MAX}")
    return out
