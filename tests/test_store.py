from pathlib import Path

import pytest

from affvid.store import Store


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "db" / "a.db")


def _add(store, **kw):
    base = dict(run_id="r1", kol="linh", product_name="Máy xay", affiliate_url="https://s.shopee.vn/x", style="gia_soc",
                tts="fpt", lipsync="fal", path=Path("/tmp/v.mp4"), cost_vnd=7540, holding=True)
    base.update(kw)
    return store.add_video(**base)


def test_add_get_and_list_by_status(store):
    a = _add(store)
    b = _add(store, style="so_sanh")
    store.set_status(b, "rejected")
    assert store.get(a).status == "pending" and store.get(a).holding is True
    assert [v.id for v in store.list("pending")] == [a]
    assert {v.id for v in store.list()} == {a, b}
    assert store.get(999) is None


def test_set_status_with_post_id_and_error(store):
    a = _add(store)
    store.set_status(a, "posted", fb_post_id="123_456")
    assert store.get(a).fb_post_id == "123_456"
    store.set_status(a, "approved", error="token hết hạn")
    assert store.get(a).error == "token hết hạn"


def test_month_cost(store):
    store.add_cost("r1", "script:linh", 400, at="2026-11-16T10:00:00")
    store.add_cost("r1", "tts:linh:fpt:shared", 600, at="2026-11-20T10:00:00")
    store.add_cost("r0", "x", 999, at="2026-10-31T23:00:00")
    assert store.month_cost_vnd("2026-11") == 1000


def test_alert_flag_once(store):
    assert not store.alert_sent("80", "2026-11")
    store.mark_alert("80", "2026-11")
    assert store.alert_sent("80", "2026-11") and not store.alert_sent("80", "2026-12")


def test_stats_and_notified_and_meta(store):
    a = _add(store)
    store.add_stat(a, "facebook", "2026-11-16", views=1200, clicks=40, orders=3, commission_vnd=45000)
    s = store.stats_summary()
    assert s["by_kol"]["linh"]["views"] == 1200 and s["by_style"]["gia_soc"]["orders"] == 3
    assert s["by_platform"]["facebook"]["commission_vnd"] == 45000
    assert [v.id for v in store.unnotified()] == [a]
    store.mark_notified(a)
    assert store.unnotified() == []
    store.set_meta("last_daily", "2026-11-16")
    assert store.get_meta("last_daily") == "2026-11-16" and store.get_meta("x") is None


def test_persists_across_instances(tmp_path):
    p = tmp_path / "a.db"
    a = _add(Store(p))
    assert Store(p).get(a).product_name == "Máy xay"
