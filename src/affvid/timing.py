"""Mốc thời gian từng từ: từ dữ liệu căn chỉnh ký tự của dịch vụ giọng đọc, hoặc ước lượng."""
from __future__ import annotations

import unicodedata

from affvid.models import Word

PUNCT = ".,!?…;:"


def estimate_word_times(text: str, duration: float) -> list[Word]:
    """Chia thời lượng theo trọng số: số ký tự của từ, cộng 3 nếu từ kết thúc bằng dấu câu (ngắt nghỉ)."""
    words = unicodedata.normalize("NFC", text).split()
    if not words:
        return []
    weights = [len(w) + (3 if w[-1] in PUNCT else 0) for w in words]
    total = sum(weights)
    out, t = [], 0.0
    for i, (w, wt) in enumerate(zip(words, weights)):
        end = duration if i == len(words) - 1 else t + duration * wt / total
        out.append(Word(text=w, start=t, end=end))
        t = end
    return out


def words_from_char_alignment(chars: list[str], starts: list[float], ends: list[float]) -> list[Word]:
    out: list[Word] = []
    cur, s0, e0 = "", None, None
    for c, s, e in zip(chars, starts, ends):
        if c.isspace():
            if cur:
                out.append(Word(text=unicodedata.normalize("NFC", cur), start=s0, end=e0))
            cur, s0 = "", None
            continue
        if not cur:
            s0 = s
        cur += c
        e0 = e
    if cur:
        out.append(Word(text=unicodedata.normalize("NFC", cur), start=s0, end=e0))
    return out
