import unicodedata

import pytest

from affvid.timing import estimate_word_times, words_from_char_alignment

TEXT = "Máy xay sinh tố mini, sạc USB rất tiện cho mọi người"


def test_estimate_covers_duration_exactly():
    w = estimate_word_times(TEXT, 4.0)
    assert len(w) == len(TEXT.split())
    assert w[0].start == 0 and w[-1].end == pytest.approx(4.0)
    assert all(a.end == pytest.approx(b.start) for a, b in zip(w, w[1:]))
    assert all(x.end > x.start for x in w)


def test_estimate_gives_punctuation_pause():
    w = {x.text: x for x in estimate_word_times("mini, mini nha", 3.0)}
    first, second = estimate_word_times("mini, mini nha", 3.0)[:2]
    assert (first.end - first.start) > (second.end - second.start)


def test_estimate_vietnamese_nfc():
    a = estimate_word_times(TEXT, 4.0)
    b = estimate_word_times(unicodedata.normalize("NFD", TEXT), 4.0)
    assert [(x.text, round(x.start, 6)) for x in a] == [(x.text, round(x.start, 6)) for x in b]


def test_estimate_empty_text():
    assert estimate_word_times("   ", 2.0) == []


def test_words_from_char_alignment_groups_on_spaces():
    chars = list("Xin chào bạn")
    starts = [i * 0.1 for i in range(len(chars))]
    ends = [s + 0.1 for s in starts]
    w = words_from_char_alignment(chars, starts, ends)
    assert [x.text for x in w] == ["Xin", "chào", "bạn"]
    assert w[0].start == 0 and w[1].start == pytest.approx(0.4) and w[2].end == pytest.approx(1.2)
