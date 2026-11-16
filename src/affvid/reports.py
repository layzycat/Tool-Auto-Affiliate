"""Báo cáo tối và cảnh báo chi phí tháng."""
from __future__ import annotations

from datetime import date, datetime

from affvid.config import Settings
from affvid.store import Store


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


def _num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def daily_report(store: Store, settings: Settings, day: date) -> str:
    rows = store.stats_rows(day.isoformat())
    month = day.strftime("%Y-%m")
    cost = store.month_cost_vnd(month)
    budget = settings.monthly_budget_vnd
    lines = [f"📊 Báo cáo {day.strftime('%d/%m')}"]
    posted = store.posted_on(day.isoformat())
    if not rows:
        lines.append(f"Đã đăng: {posted} video · Chưa có số liệu lượt xem/đơn hôm nay.")
    else:
        tot = {k: sum(r[k] for r in rows) for k in ("views", "clicks", "orders", "commission_vnd")}
        best = max(rows, key=lambda r: r["views"])
        lines += [f"Đã đăng: {posted} video · Lượt xem: {_num(tot['views'])} · Bấm link: {_num(tot['clicks'])}",
                  f"Đơn: {tot['orders']} · Hoa hồng: {_vnd(tot['commission_vnd'])}",
                  f"Video tốt nhất: {best['product_name']} ({_num(best['views'])} lượt xem)"]
    pct = round(cost * 100 / budget) if budget else 0
    lines.append(f"Chi phí AI tháng này: {_vnd(cost)} / {_vnd(budget)} ({pct}%)")
    return "\n".join(lines)


def budget_alerts(store: Store, settings: Settings, month: str) -> list[str]:
    cost, budget = store.month_cost_vnd(month), settings.monthly_budget_vnd
    out = []
    if budget and cost >= budget and not store.alert_sent("100", month):
        store.mark_alert("100", month)
        store.mark_alert("80", month)
        out.append(f"⛔ Chi phí AI tháng {month} đã chạm trần {_vnd(budget)} ({_vnd(cost)}). Tool ngừng tạo video mới.")
    elif budget and cost >= 0.8 * budget and not store.alert_sent("80", month):
        store.mark_alert("80", month)
        out.append(f"⚠️ Chi phí AI tháng {month} đã tới 80% trần: {_vnd(cost)} / {_vnd(budget)}.")
    return out


def due_daily_report(now: datetime, last_sent: str | None) -> bool:
    return now.hour >= 21 and last_sent != now.date().isoformat()
