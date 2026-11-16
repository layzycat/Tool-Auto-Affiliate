"""Viết kịch bản video bằng Claude."""
from __future__ import annotations

import re

from pydantic import BaseModel

from affvid.costs import CostLedger
from affvid.models import CostEntry, Product, Script
from affvid.persona import Persona, load_all

MODEL = "claude-opus-5-5"
# USD / 1M token (input, output). Model dự phòng tính theo giá Opus 5.5.
PRICES = {"claude-opus-5-5": (4.0, 20.0)}

HOOK_STYLES = {
    "gia_soc": "Mở đầu bằng mức giá gây bất ngờ so với công dụng.",
    "van_de_giai_phap": "Mở đầu bằng một vấn đề quen thuộc hằng ngày mà sản phẩm giải quyết.",
    "so_sanh": "Mở đầu bằng so sánh với cách làm cũ hoặc sản phẩm đắt tiền hơn.",
}

SYSTEM = """Bạn viết kịch bản video ngắn (TikTok/Reels, dọc) review sản phẩm Shopee cho người Việt.
Người nói là một KOL AI được mô tả ở phần sau; giữ đúng tính cách và cách xưng hô của KOL đó.

Quy tắc bắt buộc:
- hook: câu mở đầu đọc trong 5-8 giây (15-25 từ), phải khiến người xem dừng lướt.
- body: giới thiệu điểm nổi bật, cụ thể, dễ hiểu.
- cta: 3-5 giây (8-15 từ), mời bấm link ở bình luận.
- Tổng hook + body + cta khoảng 60-110 từ (video 20-40 giây).
- Trong hook, body, cta: MỌI con số phải viết bằng chữ tiếng Việt (ví dụ "một trăm chín mươi chín nghìn đồng", "mười hai phần trăm"). Không dùng chữ số.
- title_text: tiêu đề chữ to trên video, tối đa 40 ký tự, được dùng chữ số.
- Chỉ dùng thông tin được cung cấp. Không bịa công dụng, không hứa hẹn quá mức.
- Trung thực: KOL là nhân vật AI, KHÔNG BAO GIỜ nói đã dùng thử, đã mua, đang dùng hay sở hữu sản phẩm.
  Chỉ nói kiểu "soi đánh giá", "so giá", "điểm đáng mua" dựa trên thông tin sản phẩm."""

CLAIM_PATTERNS = [
    r"(đã|từng)\s+(dùng|xài|mua)",
    r"dùng thử",
    r"xài thử",
    r"(dùng|xài)\s+rồi",
    r"mua về (dùng|xài)",
]
_CLAIMS = [re.compile(p, re.IGNORECASE) for p in CLAIM_PATTERNS]


def _persona_block(p: Persona) -> str:
    return (f"KOL dẫn video này: {p.name}, {p.age} tuổi, {'nữ' if p.gender == 'nu' else 'nam'}.\n"
            f"Tính cách: {p.personality}.\n"
            f"Xưng \"{p.self_ref}\", gọi người xem là \"{p.audience_ref}\". Không xưng \"mình\" hay \"tôi\".\n"
            f"Câu cửa miệng (dùng tự nhiên khi hợp, không bắt buộc): \"{p.catchphrase}\".")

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


def write_script(product: Product, hook_style: str, persona: Persona, client, ledger: CostLedger, run_id: str,
                 other_names: list[str] | None = None) -> Script:
    if other_names is None:
        other_names = [p.name for p in load_all() if p.id != persona.id]
    system = [{"type": "text", "text": SYSTEM}, {"type": "text", "text": _persona_block(persona)}]
    if hook_style not in HOOK_STYLES:
        raise ValueError(f"Kiểu mở đầu không hợp lệ: {hook_style}. Chọn: {list(HOOK_STYLES)}")
    messages = [{"role": "user", "content": _prompt(product, hook_style)}]
    for attempt in range(2):
        resp = client.beta.messages.parse(
            model=MODEL, max_tokens=4000, system=system, messages=messages,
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
        problems = _problems(d, other_names)
        if not problems:
            return Script(hook=d.hook, body=d.body, cta=d.cta, hook_style=hook_style,
                          title_text=d.title_text, kol=persona.id)
        messages = messages + [
            {"role": "assistant", "content": d.model_dump_json()},
            {"role": "user", "content": "Viết lại, sửa các lỗi sau: " + "; ".join(problems)},
        ]
    raise ScriptError("Kịch bản vẫn sai sau khi thử lại: " + "; ".join(problems))


def _problems(d: ScriptDraft, other_names: list[str]) -> list[str]:
    out = []
    spoken = " ".join((d.hook, d.body, d.cta))
    if any(c.search(spoken) for c in _CLAIMS):
        out.append("không được nói đã dùng thử/mua/sở hữu sản phẩm (KOL là nhân vật AI)")
    for name in other_names:
        if re.search(rf"\b{re.escape(name)}\b", spoken):
            out.append(f"sai xưng hô: lời đọc nhắc tên {name}, phải xưng đúng tên KOL dẫn video")
    if any(_DIGIT.search(t) for t in (d.hook, d.body, d.cta)):
        out.append("còn chữ số trong hook/body/cta, mọi con số phải viết bằng chữ")
    if len(d.title_text) > TITLE_MAX:
        out.append(f"title_text dài {len(d.title_text)} ký tự, tối đa {TITLE_MAX}")
    return out
