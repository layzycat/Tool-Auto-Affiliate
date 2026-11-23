"""Viết kịch bản video bằng Claude."""
from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel

from affvid.costs import CostLedger
from affvid.models import CostEntry, Product, Script
from affvid.persona import Persona, load_all

MODEL = "claude-opus-5-5"
# USD / 1M token (input, output). Model dự phòng tính theo giá Opus 5.5.
PRICES = {"claude-opus-5-5": (4.0, 20.0), "gemini-3.8-flash": (0.75, 3.75)}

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

# Câu "KOL đã dùng/mua/sở hữu" phải gắn với người nói (tên KOL, "mình", "tôi") để không bắt nhầm
# câu trích đánh giá như "nhiều người đã mua". Động từ, trạng từ không phân biệt hoa thường;
# tên KOL phân biệt hoa thường (tránh "thông minh", "linh kiện").
_V = r"(?i:dùng|xài|sử dụng|mua|thử|test|trải nghiệm)"
_V_OWN = r"(?i:dùng|xài|sử dụng|mua)"
_MARK = r"(?i:đã|đang|từng|vừa|mới)"


def _claim_regexes(self_ref: str) -> list[re.Pattern]:
    spk = rf"(?:\b(?:{re.escape(self_ref)}|[Mm]ình|[Tt]ôi)\b)"
    start = r"(?:^|[.!?,;:]\s*)"
    also = r"(?:\s+(?i:cũng))?"
    return [re.compile(p) for p in (
        rf"{spk}{also}\s+{_MARK}\s+{_V}\b",                                  # Linh đang dùng / Minh đã thử
        rf"{spk}{also}\s+{_V_OWN}(?:\s+\S+){{0,4}}?\s+(?i:rồi|nay)\b",           # Minh mua rồi / Linh dùng được hai tuần rồi
        rf"{spk}{also}\s+{_V}\s+(?i:được|thử)\b",                              # Linh sử dụng được / Linh dùng thử
        rf"{spk}\s+(?i:có|sở hữu)\s+(?i:một|1|mấy|hai)?\s*(?i:cái|chiếc|bộ)\b",   # Linh có một cái
        rf"{start}{_MARK}\s+{_V}\b",                                          # (chủ ngữ ẩn) Đã mua về dùng
    )]


def find_claims(text: str, self_ref: str) -> list[str]:
    """Các cụm KOL tự nhận đã dùng/mua/sở hữu sản phẩm."""
    text = unicodedata.normalize("NFC", text)
    return [m.group(0).strip(" .,!?;:") for r in _claim_regexes(unicodedata.normalize("NFC", self_ref))
            for m in r.finditer(text)]


# Từ ghép thông dụng bắt đầu bằng tên KOL, không phải xưng tên.
_NAME_COMPOUNDS = r"(?i:hoạt|kiện|động|tinh|bạch|họa|hoạ|chứng|mẫn|thiêng|tính|đạo)"


def find_other_names(text: str, names: list[str]) -> list[str]:
    text = unicodedata.normalize("NFC", text)
    return [n for n in names if re.search(rf"\b{re.escape(n)}\b(?!\s+{_NAME_COMPOUNDS}\b)", text)]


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
        ledger.add(CostEntry(run_id=run_id, item=f"script:{persona.id}", provider="anthropic",
                             units=resp.usage.input_tokens + resp.usage.output_tokens, unit="tokens",
                             usd=resp.usage.input_tokens * pin / 1e6 + resp.usage.output_tokens * pout / 1e6))
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ScriptError(f"Claude không trả kịch bản (stop_reason={resp.stop_reason})")
        d: ScriptDraft = resp.parsed_output
        problems = _problems(d, persona.self_ref, other_names)
        if not problems:
            return Script(hook=d.hook, body=d.body, cta=d.cta, hook_style=hook_style,
                          title_text=d.title_text, kol=persona.id)
        messages = messages + [
            {"role": "assistant", "content": d.model_dump_json()},
            {"role": "user", "content": "Viết lại, sửa các lỗi sau: " + "; ".join(problems)},
        ]
    raise ScriptError("Kịch bản vẫn sai sau khi thử lại: " + "; ".join(problems))


class HookDraft(BaseModel):
    style: str
    hook: str


class ScriptSetDraft(BaseModel):
    hooks: list[HookDraft]
    body: str
    cta: str
    title_text: str
    highlights: list[str]


def _set_prompt(product: Product, styles: list[str]) -> str:
    base = _prompt(product, styles[0]).rsplit("\n\nKiểu mở đầu:", 1)[0]
    kinds = "\n".join(f"- {s}: {HOOK_STYLES[s]}" for s in styles)
    return (f"{base}\n\nViết {len(styles)} câu mở đầu (hooks), mỗi câu đúng một kiểu sau (style = mã kiểu):\n{kinds}\n"
            "Dùng CHUNG một body, một cta, một title_text cho mọi câu mở đầu; body phải nối tự nhiên sau từng câu mở đầu.\n"
            "highlights: 1-3 cụm từ khóa (giá viết bằng chữ, tính năng chính) TRÍCH NGUYÊN VĂN từ hook/body/cta để tô màu.")


def write_script_set(product: Product, persona: Persona, client, ledger: CostLedger, run_id: str,
                     styles: list[str] | None = None, other_names: list[str] | None = None) -> list[Script]:
    """Một lần gọi Claude → một Script cho mỗi kiểu mở đầu, dùng chung thân bài, câu kết, tiêu đề."""
    styles = list(styles or HOOK_STYLES)
    bad = [s for s in styles if s not in HOOK_STYLES]
    if bad:
        raise ValueError(f"Kiểu mở đầu không hợp lệ: {bad}. Chọn: {list(HOOK_STYLES)}")
    if other_names is None:
        other_names = [p.name for p in load_all() if p.id != persona.id]
    system = [{"type": "text", "text": SYSTEM}, {"type": "text", "text": _persona_block(persona)}]
    messages = [{"role": "user", "content": _set_prompt(product, styles)}]
    for attempt in range(2):
        resp = client.beta.messages.parse(
            model=MODEL, max_tokens=6000, system=system, messages=messages,
            output_format=ScriptSetDraft, output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        pin, pout = PRICES.get(resp.model, PRICES[MODEL])
        ledger.add(CostEntry(run_id=run_id, item=f"script:{persona.id}", provider="anthropic",
                             units=resp.usage.input_tokens + resp.usage.output_tokens, unit="tokens",
                             usd=resp.usage.input_tokens * pin / 1e6 + resp.usage.output_tokens * pout / 1e6))
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ScriptError(f"Claude không trả kịch bản (stop_reason={resp.stop_reason})")
        d: ScriptSetDraft = resp.parsed_output
        by_style = {h.style: h.hook for h in d.hooks}
        problems = []
        missing = [s for s in styles if s not in by_style]
        if missing or len(d.hooks) != len(by_style):
            problems.append(f"cần đúng một câu mở đầu cho mỗi kiểu {styles}, đang thiếu {missing} hoặc bị trùng")
        for s in styles:
            if s in by_style:
                one = ScriptDraft(hook=by_style[s], body=d.body, cta=d.cta, title_text=d.title_text)
                problems += [f"[{s}] {p}" for p in _problems(one, persona.self_ref, other_names)]
        problems = list(dict.fromkeys(problems))
        if not problems:
            spoken = unicodedata.normalize("NFC", " ".join([d.body, d.cta, *by_style.values()]))
            hl = [h for h in (unicodedata.normalize("NFC", x).strip() for x in d.highlights) if h and h.lower() in spoken.lower()][:3]
            return [Script(hook=by_style[s], body=d.body, cta=d.cta, hook_style=s, title_text=d.title_text,
                           kol=persona.id, highlights=hl) for s in styles]
        messages = messages + [
            {"role": "assistant", "content": d.model_dump_json()},
            {"role": "user", "content": "Viết lại, sửa các lỗi sau: " + "; ".join(problems)},
        ]
    raise ScriptError("Kịch bản vẫn sai sau khi thử lại: " + "; ".join(problems))


def _problems(d: ScriptDraft, self_ref: str, other_names: list[str]) -> list[str]:
    out = []
    spoken = ". ".join((d.hook, d.body, d.cta))  # mỗi phần là một câu riêng
    for phrase in find_claims(spoken, self_ref):
        out.append(f"không được nói \"{phrase}\" như thể KOL đã dùng thử/mua/sở hữu sản phẩm (KOL là nhân vật AI)")
    for name in find_other_names(spoken, other_names):
        out.append(f"sai xưng hô: lời đọc nhắc tên {name}, phải xưng đúng tên KOL dẫn video")
    if any(_DIGIT.search(t) for t in (d.hook, d.body, d.cta)):
        out.append("còn chữ số trong hook/body/cta, mọi con số phải viết bằng chữ")
    if len(d.title_text) > TITLE_MAX:
        out.append(f"title_text dài {len(d.title_text)} ký tự, tối đa {TITLE_MAX}")
    return out
