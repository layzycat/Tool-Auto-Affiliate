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
    assert e.item == "script" and e.provider == "anthropic"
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
