from affvid.costs import CostLedger
from affvid.models import CostEntry


def test_ledger_totals_in_vnd(tmp_path):
    led = CostLedger(tmp_path / "costs.jsonl")
    led.add(CostEntry(run_id="r1", item="fpt+fal", provider="fal", units=8, unit="s", usd=0.40))
    led.add(CostEntry(run_id="r1", item="fpt+fal", provider="fpt", units=300, unit="chars", usd=0.01))
    led.add(CostEntry(run_id="r1", item="eleven+fal", provider="fal", units=8, unit="s", usd=0.40))
    led.add(CostEntry(run_id="r2", item="fpt+fal", provider="fal", units=8, unit="s", usd=9.0))
    assert led.total_vnd("r1", "fpt+fal", usd_to_vnd=26000) == 10660
    assert led.total_vnd("r1", usd_to_vnd=26000) == 21060


def test_ledger_persists_across_instances(tmp_path):
    path = tmp_path / "costs.jsonl"
    CostLedger(path).add(CostEntry(run_id="r1", item="x", provider="p", units=1, unit="s", usd=1.0))
    assert CostLedger(path).total_vnd("r1", usd_to_vnd=26000) == 26000
