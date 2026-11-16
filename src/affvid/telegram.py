"""Telegram bot: gửi video chờ duyệt kèm nút Đăng / Bỏ / Làm lại, nhận lệnh từ chủ dự án."""
from __future__ import annotations

import json

import httpx

from affvid import actions
from affvid.config import Settings
from affvid.store import Store, VideoRow

STYLE_NAMES = {"gia_soc": "Giá sốc", "van_de_giai_phap": "Vấn đề → giải pháp", "so_sanh": "So sánh"}


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


class Telegram:
    def __init__(self, token: str, chat_id: str, http: httpx.Client | None = None):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id = str(chat_id)
        self.http = http or httpx.Client(timeout=60)

    @staticmethod
    def _ok(r: httpx.Response) -> bool:
        try:
            return r.status_code < 400 and bool(r.json().get("ok"))
        except ValueError:
            return False

    def send_text(self, text: str) -> bool:
        return self._ok(self.http.post(f"{self.base}/sendMessage", json={"chat_id": self.chat_id, "text": text}))

    def send_video(self, row: VideoRow) -> bool:
        caption = (f"🎬 Video #{row.id}: {row.product_name}\n"
                   f"KOL: {actions.KOL_NAMES.get(row.kol, row.kol)} · Mở đầu: {STYLE_NAMES.get(row.style, row.style)}\n"
                   f"Chi phí: {_vnd(row.cost_vnd)} · Ảnh cầm SP: {'có' if row.holding else 'không'}")
        markup = {"inline_keyboard": [[
            {"text": "✅ Đăng", "callback_data": f"approve:{row.id}"},
            {"text": "❌ Bỏ", "callback_data": f"reject:{row.id}"},
            {"text": "🔄 Làm lại câu mở đầu", "callback_data": f"redo:{row.id}"}]]}
        with row.path.open("rb") as f:
            return self._ok(self.http.post(f"{self.base}/sendVideo",
                           data={"chat_id": self.chat_id, "caption": caption, "reply_markup": json.dumps(markup)},
                           files={"video": (row.path.name, f, "video/mp4")}, timeout=300))

    def get_updates(self, offset: int, timeout: int = 30) -> list[dict]:
        r = self.http.get(f"{self.base}/getUpdates", params={"offset": offset, "timeout": timeout},
                          timeout=timeout + 10)
        data = r.json() if r.content else {}
        if not data.get("ok"):
            raise RuntimeError(f"Telegram getUpdates lỗi: {data.get('description') or r.status_code}")
        return data.get("result", [])

    def answer_callback(self, callback_id: str, text: str) -> None:
        self.http.post(f"{self.base}/answerCallbackQuery", json={"callback_query_id": callback_id, "text": text[:190]})


def _chat_of(update: dict) -> str | None:
    if "callback_query" in update:
        return str(update["callback_query"].get("message", {}).get("chat", {}).get("id"))
    if "message" in update:
        return str(update["message"].get("chat", {}).get("id"))
    return None


def handle_update(update: dict, tg: Telegram, store: Store, settings: Settings) -> None:
    if not settings.telegram_chat_id or _chat_of(update) != str(settings.telegram_chat_id):
        return  # chỉ nghe chủ dự án
    if "callback_query" in update:
        cq = update["callback_query"]
        action, _, raw_id = (cq.get("data") or "").partition(":")
        if not raw_id.isdigit():
            return
        vid = int(raw_id)
        fn = {"approve": lambda: actions.approve(store, settings, vid), "reject": lambda: actions.reject(store, vid),
              "redo": lambda: actions.request_redo(store, vid)}.get(action)
        if fn is None:
            return
        msg = fn()
        tg.answer_callback(cq["id"], msg)
        tg.send_text(msg)
        return
    text = (update["message"].get("text") or "").strip().split("@")[0]
    if text == "/cho":
        pending = store.list("pending")
        if not pending:
            tg.send_text("Không có video nào đang chờ duyệt.")
        for row in pending:
            tg.send_video(row)
    elif text == "/baocao":
        from datetime import date

        from affvid.reports import daily_report
        tg.send_text(daily_report(store, settings, date.today()))
    elif text in ("/start", "/help"):
        tg.send_text("Lệnh: /cho (video chờ duyệt), /baocao (báo cáo hôm nay).")


def notify_new_videos(tg: Telegram, store: Store) -> None:
    for row in store.unnotified():
        try:
            sent = tg.send_video(row)
        except FileNotFoundError:
            tg.send_text(f"Không tìm thấy file video #{row.id}: {row.path}")
            continue
        except Exception:  # noqa: BLE001 - một video lỗi không chặn các video khác
            continue
        if sent:
            store.mark_notified(row.id)
