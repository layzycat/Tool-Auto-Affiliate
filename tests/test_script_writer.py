from types import SimpleNamespace

import pytest

from affvid.costs import CostLedger
from affvid.script_writer import ScriptDraft, ScriptError, write_script

GOOD = ScriptDraft(
    hook="Một trăm chín mươi chín nghìn mà xay sinh tố ngon vậy đó mọi người",
    body="Cối ba trăm tám mươi mi li lít, sạc USB, mang đi làm cực tiện.",
    cta="Link ở bình luận nha mọi người, Linh soi kỹ rồi mới dám chỉ nha",
    title_text="Máy xay mini 199k",
)
BAD = GOOD.model_copy(update={"hook": "Chỉ 199.000đ thôi mọi người"})


class FakeClient:
    def __init__(self, drafts):
        self.drafts = list(drafts)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            parsed_output=self.drafts.pop(0), stop_reason="end_turn", model=kwargs["model"],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500))


def test_write_script_parses_and_logs_cost(demo_product, tmp_path, linh):
    led = CostLedger(tmp_path / "c.jsonl")
    client = FakeClient([GOOD])
    s = write_script(demo_product, "gia_soc", linh, client, led, "r1")
    assert s.hook == GOOD.hook and s.hook_style == "gia_soc" and s.title_text == GOOD.title_text
    assert "Máy xay sinh tố cầm tay mini" in str(client.calls[0]["messages"])
    [e] = led.entries()
    assert e.item == "script:linh" and e.provider == "anthropic"
    assert e.usd == pytest.approx(1000 * 4 / 1e6 + 500 * 20 / 1e6)


def test_digits_in_spoken_parts_trigger_one_retry(demo_product, tmp_path, linh):
    led = CostLedger(tmp_path / "c.jsonl")
    client = FakeClient([BAD, GOOD])
    s = write_script(demo_product, "gia_soc", linh, client, led, "r1")
    assert s.hook == GOOD.hook
    assert len(client.calls) == 2 and len(led.entries()) == 2


def test_digits_twice_raises(demo_product, tmp_path, linh):
    client = FakeClient([BAD, BAD])
    with pytest.raises(ScriptError, match="chữ số"):
        write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")


def test_digits_allowed_in_title(demo_product, tmp_path, linh):
    client = FakeClient([GOOD])  # title_text has "199k"
    write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert len(client.calls) == 1


def test_unknown_hook_style_raises(demo_product, tmp_path, linh):
    with pytest.raises(ValueError):
        write_script(demo_product, "abc", linh, FakeClient([GOOD]), CostLedger(tmp_path / "c.jsonl"), "r1")


def test_title_over_40_chars_triggers_retry(demo_product, tmp_path, linh):
    long = GOOD.model_copy(update={"title_text": "Máy xay sinh tố cầm tay mini sạc USB 380ml"})
    assert len(long.title_text) > 40
    client = FakeClient([long, GOOD])
    s = write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert s.title_text == GOOD.title_text and len(client.calls) == 2


def test_price_sent_with_vietnamese_thousands_separator(demo_product, tmp_path, linh):
    client = FakeClient([GOOD])
    write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    prompt = str(client.calls[0]["messages"])
    assert "199.000đ" in prompt and "199,000" not in prompt


@pytest.mark.parametrize("bad", ["Linh dùng thử rồi nè mọi người", "mình xài rồi thấy ổn lắm", "đã mua về dùng một tuần"])
def test_usage_claims_trigger_retry(bad, linh, demo_product, tmp_path):
    client = FakeClient([GOOD.model_copy(update={"body": bad}), GOOD])
    write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert len(client.calls) == 2


def test_usage_claims_twice_raises(linh, demo_product, tmp_path):
    bad = GOOD.model_copy(update={"hook": "Linh dùng thử rồi, xịn lắm mọi người"})
    with pytest.raises(ScriptError, match="dùng thử"):
        write_script(demo_product, "gia_soc", linh, FakeClient([bad, bad]), CostLedger(tmp_path / "c.jsonl"), "r1")


def test_minh_script_mentioning_linh_triggers_retry(minh, demo_product, tmp_path):
    wrong = GOOD.model_copy(update={"cta": "Link ở bình luận nha, Linh chỉ cho mọi người rồi đó"})
    ok = GOOD.model_copy(update={"cta": "Link ở bình luận nha anh em"})
    client = FakeClient([wrong, ok])
    s = write_script(demo_product, "gia_soc", minh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert len(client.calls) == 2 and s.kol == "minh"


def test_persona_block_in_system_prompt(linh, demo_product, tmp_path):
    client = FakeClient([GOOD])
    write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    sys = str(client.calls[0]["system"])
    assert "Linh" in sys and "mọi người" in sys and "22" in sys and "Linh soi kỹ rồi mới dám chỉ nha" in sys


def test_script_records_kol_id(linh, demo_product, tmp_path):
    s = write_script(demo_product, "gia_soc", linh, FakeClient([GOOD]), CostLedger(tmp_path / "c.jsonl"), "r1")
    assert s.kol == "linh"


from affvid.script_writer import find_claims, find_other_names  # noqa: E402

SHOULD_FLAG = [
    ("Linh", "Linh đang dùng cái này nè"), ("Minh", "Minh mua rồi nè anh em"),
    ("Linh", "Linh sử dụng được một tháng"), ("Minh", "Minh đã sử dụng hai tuần"),
    ("Linh", "Linh đã thử rồi"), ("Linh", "Linh dùng được hai tuần rồi"),
    ("Minh", "Minh xài mấy tháng nay"), ("Linh", "Linh có một cái ở nhà"),
    ("Linh", "Linh dùng thử rồi nè"), ("Linh", "mình xài rồi thấy ổn lắm"), ("Linh", "Đã mua về dùng một tuần"),
    ("Linh", "Linh đã dùng rồi"),
]
SHOULD_PASS = [
    ("Linh", "Hơn mười nghìn người đã mua và khen"), ("Linh", "Người đã dùng chấm năm sao"),
    ("Linh", "Nhiều chị em từng dùng đều khen"), ("Linh", "Mọi người nên dùng thử nha"),
    ("Linh", "Shop có cho dùng thử"), ("Linh", "Dùng rồi là mê luôn"),
    ("Linh", "Linh thử so giá ba shop rồi"), ("Minh", "Máy thông minh đang dùng chip mới"),
    ("Minh", "Anh em đã mua đều khen"),
]


@pytest.mark.parametrize("self_ref,text", SHOULD_FLAG)
def test_claims_flagged(self_ref, text):
    import unicodedata
    assert find_claims(text, self_ref)
    assert find_claims(unicodedata.normalize("NFD", text), self_ref)  # chữ tổ hợp dạng NFD vẫn bị bắt


@pytest.mark.parametrize("self_ref,text", SHOULD_PASS)
def test_review_quotes_not_flagged(self_ref, text):
    assert find_claims(text, self_ref) == []


def test_retry_message_quotes_offending_phrase(linh, demo_product, tmp_path):
    client = FakeClient([GOOD.model_copy(update={"body": "Linh đang dùng cái này nè"}), GOOD])
    write_script(demo_product, "gia_soc", linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert "Linh đang dùng" in str(client.calls[1]["messages"][-1])


@pytest.mark.parametrize("text", ["Linh hoạt gấp gọn, mang đi đâu cũng được", "Linh kiện chắc chắn",
                                  "Minh bạch giá, không phụ phí"])
def test_common_compounds_not_treated_as_names(text):
    assert find_other_names(text, ["Linh", "Minh"]) == []


def test_real_name_still_detected():
    assert find_other_names("Link ở bình luận, Linh chỉ rồi đó", ["Linh"]) == ["Linh"]


from affvid.script_writer import HookDraft, ScriptSetDraft, write_script_set  # noqa: E402

SET_GOOD = ScriptSetDraft(
    hooks=[HookDraft(style="gia_soc", hook="Một trăm chín mươi chín nghìn mà xay ngon vậy đó mọi người"),
           HookDraft(style="van_de_giai_phap", hook="Sáng nào cũng vội mà vẫn muốn có ly sinh tố"),
           HookDraft(style="so_sanh", hook="Máy xay to thì cồng kềnh, cái này nhỏ gọn hơn hẳn")],
    body="Cối ba trăm tám mươi mi li lít, sạc USB, mang đi làm cực tiện.",
    cta="Link ở bình luận nha mọi người", title_text="Máy xay mini 199k",
    highlights=["một trăm chín mươi chín nghìn", "sạc USB"])


def test_script_set_returns_one_script_per_style_sharing_body(linh, demo_product, tmp_path):
    out = write_script_set(demo_product, linh, FakeClient([SET_GOOD]), CostLedger(tmp_path / "c.jsonl"), "r1")
    assert [s.hook_style for s in out] == ["gia_soc", "van_de_giai_phap", "so_sanh"]
    assert len({(s.body, s.cta, s.title_text) for s in out}) == 1
    assert all(s.kol == "linh" for s in out)
    assert out[1].hook.startswith("Sáng nào")


def test_script_set_missing_style_triggers_retry(linh, demo_product, tmp_path):
    missing = SET_GOOD.model_copy(update={"hooks": SET_GOOD.hooks[:2]})
    client = FakeClient([missing, SET_GOOD])
    write_script_set(demo_product, linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert len(client.calls) == 2


def test_script_set_claim_in_one_hook_triggers_retry(linh, demo_product, tmp_path):
    bad_hooks = [SET_GOOD.hooks[0], HookDraft(style="van_de_giai_phap", hook="Linh đang dùng cái này mỗi sáng"), SET_GOOD.hooks[2]]
    client = FakeClient([SET_GOOD.model_copy(update={"hooks": bad_hooks}), SET_GOOD])
    write_script_set(demo_product, linh, client, CostLedger(tmp_path / "c.jsonl"), "r1")
    assert len(client.calls) == 2


def test_highlights_not_in_text_are_dropped(linh, demo_product, tmp_path):
    d = SET_GOOD.model_copy(update={"highlights": ["một trăm chín mươi chín nghìn", "không có thật"]})
    out = write_script_set(demo_product, linh, FakeClient([d]), CostLedger(tmp_path / "c.jsonl"), "r1")
    assert out[0].highlights == ["một trăm chín mươi chín nghìn"]


def test_highlights_match_after_nfc(linh, demo_product, tmp_path):
    import unicodedata
    d = SET_GOOD.model_copy(update={"highlights": [unicodedata.normalize("NFD", "sạc USB")]})
    out = write_script_set(demo_product, linh, FakeClient([d]), CostLedger(tmp_path / "c.jsonl"), "r1")
    assert out[0].highlights == ["sạc USB"]


def test_script_set_cost_logged_under_kol(linh, demo_product, tmp_path):
    led = CostLedger(tmp_path / "c.jsonl")
    write_script_set(demo_product, linh, FakeClient([SET_GOOD]), led, "r1")
    assert [e.item for e in led.entries()] == ["script:linh"]
