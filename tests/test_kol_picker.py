from types import SimpleNamespace

import pytest

from affvid.costs import CostLedger
from affvid.kol_picker import KolChoice, pick_kol
from affvid.persona import load_all


class FakeClient:
    def __init__(self, fit):
        self.fit, self.calls = fit, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(parsed_output=KolChoice(fit=self.fit), stop_reason="end_turn", model=kw["model"],
                               usage=SimpleNamespace(input_tokens=500, output_tokens=20))


def _pick(fit, counts, tmp_path, demo_product):
    led = CostLedger(tmp_path / "c.jsonl")
    client = FakeClient(fit)
    return pick_kol(demo_product, load_all(), client, led, "r1", counts), led, client


@pytest.mark.parametrize("fit,counts,expected", [
    (["linh"], {}, "linh"),
    (["minh"], {"minh": 9}, "minh"),
    (["linh", "minh"], {"linh": 3, "minh": 1}, "minh"),
    (["linh", "minh"], {}, "linh"),
    (["lan"], {"linh": 2, "minh": 0}, "minh"),
    ([], {"linh": 0, "minh": 5}, "linh"),
])
def test_pick_rules(fit, counts, expected, tmp_path, demo_product):
    p, _, _ = _pick(fit, counts, tmp_path, demo_product)
    assert p.id == expected


def test_logs_cost_and_sends_categories(tmp_path, demo_product):
    _, led, client = _pick(["linh"], {}, tmp_path, demo_product)
    [e] = led.entries()
    assert e.item == "kol_pick" and e.provider == "anthropic"
    prompt = str(client.calls[0]["messages"])
    assert "mỹ phẩm" in prompt and "đồ điện tử" in prompt and demo_product.name in prompt
