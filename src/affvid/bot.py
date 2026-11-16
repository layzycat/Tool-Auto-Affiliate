"""Vòng chạy Telegram bot: nhận nút bấm/lệnh, gửi video mới, cảnh báo chi phí, báo cáo 21:00.

Chạy:  uv run python -m affvid.bot
"""
from __future__ import annotations

import sys
import time
from datetime import datetime

from affvid.config import load_settings
from affvid.reports import budget_alerts, daily_report, due_daily_report
from affvid.store import Store
from affvid.telegram import Telegram, handle_update, notify_new_videos


def step(tg: Telegram, store: Store, settings, offset: int) -> int:
    """Một vòng: xử lý tin nhắn/nút bấm, gửi video mới, cảnh báo, báo cáo. Lỗi từng phần không làm dừng bot."""
    for u in tg.get_updates(offset):
        offset = u["update_id"] + 1
        try:
            handle_update(u, tg, store, settings)
        except Exception as e:  # noqa: BLE001
            print(f"Lỗi xử lý tin nhắn: {e}", file=sys.stderr)
            try:
                tg.send_text(f"Lỗi khi xử lý thao tác: {e}")
            except Exception:  # noqa: BLE001
                pass
    notify_new_videos(tg, store)
    now = datetime.now()
    for msg in budget_alerts(store, settings, now.strftime("%Y-%m")):
        tg.send_text(msg)
    if due_daily_report(now, store.get_meta("last_daily")):
        if tg.send_text(daily_report(store, settings, now.date())):
            store.set_meta("last_daily", now.date().isoformat())
    return offset


def main() -> int:
    settings = load_settings()
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        print("Lỗi: thiếu TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID trong .env", file=sys.stderr)
        return 2
    store = Store(settings.db_path)
    tg = Telegram(settings.telegram_bot_token, settings.telegram_chat_id)
    offset = 0
    print("Bot đang chạy. Ctrl+C để dừng.")
    while True:
        try:
            offset = step(tg, store, settings, offset)
        except KeyboardInterrupt:
            return 0
        except Exception as e:  # noqa: BLE001 - mạng/Telegram lỗi: chờ rồi thử lại, không dừng hẳn
            print(f"Lỗi: {e}", file=sys.stderr)
            time.sleep(10)


if __name__ == "__main__":
    sys.exit(main())
