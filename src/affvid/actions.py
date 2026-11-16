"""Thao tác Duyệt / Bỏ / Làm lại dùng chung cho Telegram bot và web."""
from __future__ import annotations

from affvid import facebook
from affvid.config import Settings
from affvid.store import Store, VideoRow
from affvid.tts.base import ProviderError

KOL_NAMES = {"linh": "Linh", "minh": "Minh"}


def caption_for(row: VideoRow) -> str:
    name = KOL_NAMES.get(row.kol, row.kol)
    return (f"{row.product_name}\n\n{name} soi giúp mọi người deal này, link ở bình luận nha.\n\n"
            "Nội dung do AI tạo. Bài viết có link tiếp thị liên kết.")


def first_comment(row: VideoRow) -> str:
    return f"Link sản phẩm: {row.affiliate_url}\n(Link tiếp thị liên kết)"


def approve(store: Store, settings: Settings, video_id: int) -> str:
    row = store.get(video_id)
    if row is None:
        return f"Không tìm thấy video #{video_id}"
    if row.status == "posted":
        return f"Video #{video_id} đã đăng rồi"
    if settings.fb_page_id and settings.fb_page_token:
        try:
            post_id = facebook.post_video(settings.fb_page_id, settings.fb_page_token, row.path,
                                          caption_for(row), first_comment(row))
        except ProviderError as e:
            posted_id = getattr(e, "video_id", None)
            if posted_id:
                store.set_status(video_id, "posted", fb_post_id=posted_id, error=str(e))
                return (f"Video #{video_id} đã lên Facebook Page nhưng bình luận link bị lỗi. "
                        f"Hãy bình luận tay: {first_comment(row)}")
            store.set_status(video_id, "approved", error=str(e))
            return f"Đăng Facebook lỗi: {e}. Video #{video_id} vẫn ở trạng thái đã duyệt."
        store.set_status(video_id, "posted", fb_post_id=post_id)
        return f"Đã đăng video #{video_id} lên Facebook Page."
    store.set_status(video_id, "approved")
    return f"Đã duyệt video #{video_id}. Đăng tay: {row.path}"


def reject(store: Store, video_id: int) -> str:
    if store.get(video_id) is None:
        return f"Không tìm thấy video #{video_id}"
    store.set_status(video_id, "rejected")
    return f"Đã bỏ video #{video_id}."


def request_redo(store: Store, video_id: int) -> str:
    if store.get(video_id) is None:
        return f"Không tìm thấy video #{video_id}"
    store.set_status(video_id, "redo")
    return f"Đã ghi nhận: làm lại câu mở đầu cho video #{video_id} ở lần chạy sau."
