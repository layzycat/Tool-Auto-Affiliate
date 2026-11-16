from datetime import date, datetime

import pytest

from affvid.config import Settings
from affvid.reports import budget_alerts, daily_report, due_daily_report
from affvid.store import Store

S = Settings(_env_file=None, monthly_budget_vnd=1_000_000)


@pytest.fixture
def store(tmp_path):
    st = Store(tmp_path / "a.db")
    for name, views in (("Máy xay", 1900), ("Tai nghe", 300)):
        v = st.add_video(run_id="r", kol="linh", product_name=name, affiliate_url="u", style="gia_soc", tts="fpt",
                         lipsync="fal", path=tmp_path / "v.mp4", cost_vnd=7000, holding=True)
        st.set_status(v, "posted", fb_post_id="x")
        st.add_stat(v, "facebook", "2026-11-16", views=views, clicks=40, orders=2, commission_vnd=26000)
    st.add_cost("r", "x", 312_000, at="2026-11-16T09:00:00")
    return st


def test_daily_report_numbers(store):
    text = daily_report(store, S, date(2026, 11, 16))
    assert "16/11" in text and "Lượt xem: 2.200" in text and "Bấm link: 80" in text
    assert "Đơn: 4" in text and "Hoa hồng: 52.000 đ" in text
    assert "312.000 đ / 1.000.000 đ" in text and "Máy xay" in text


def test_daily_report_without_stats(tmp_path):
    assert "Chưa có số liệu" in daily_report(Store(tmp_path / "b.db"), S, date(2026, 11, 16))


def test_budget_alerts_once_each(tmp_path):
    st = Store(tmp_path / "c.db")
    assert budget_alerts(st, S, "2026-11") == []
    st.add_cost("r", "x", 800_000, at="2026-11-10T00:00:00")
    first = budget_alerts(st, S, "2026-11")
    assert len(first) == 1 and "80%" in first[0]
    assert budget_alerts(st, S, "2026-11") == []
    st.add_cost("r", "x", 250_000, at="2026-11-11T00:00:00")
    second = budget_alerts(st, S, "2026-11")
    assert len(second) == 1 and "trần" in second[0]


def test_due_daily_report():
    assert not due_daily_report(datetime(2026, 11, 16, 20, 59), None)
    assert due_daily_report(datetime(2026, 11, 16, 21, 0), None)
    assert not due_daily_report(datetime(2026, 11, 16, 22, 0), "2026-11-16")
    assert due_daily_report(datetime(2026, 11, 17, 21, 5), "2026-11-16")
