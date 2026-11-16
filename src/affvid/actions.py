"""Thao tác Duyệt / Bỏ / Làm lại dùng chung cho Telegram bot và web."""
from __future__ import annotations

from affvid import facebook
from affvid.config import Settings
from affvid.store import Store, VideoRow
from affvid.tts.base import ProviderError

from datetime import date

KOL_NAMES = {"linh": "Linh", "minh": "Minh"}
AUDIENCE = {"linh": "mọi người", "minh": "anh em"}


def caption_for(row: VideoRow) -> str:
    name = KOL_NAMES.get(row.kol, row.kol)
    return (f"{row.product_name}\n\n{name} soi giúp {AUDIENCE.get(row.kol, 'mọi người')} deal này, link ở bình luận nha.\n\n"
            "Nội dung do AI tạo. Bài viết có link tiếp thị liên kết.")


def first_comment(row: VideoRow) -> str:
    return f"Link sản phẩm: {row.affiliate_url}\n(Link tiếp thị liên kết)"


def approve(store: Store, settings: Settings, video_id: int) -> str:
    row = store.get(video_id)
    if row is None:
        return f"Không tìm thấy video #{video_id}"
    if row.status == "posted":
        return f"Video #{video_id} đã đăng rồi"
    if row.status == "posting":
        return f"Video #{video_id} đang đăng, chờ chút nhé"
    if settings.fb_page_id and settings.fb_page_token:
        if store.sibling_posted_on(video_id, date.today().isoformat()):
            store.set_status(video_id, "approved")
            return (f"Hôm nay đã đăng một biến thể khác của sản phẩm này. Video #{video_id} đã duyệt, "
                    "hãy đăng vào ngày mai để tránh bị coi là nội dung trùng lặp.")
        if not store.claim_for_posting(video_id):
            return f"Video #{video_id} đang đăng hoặc đã đăng rồi"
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
        except Exception as e:  # noqa: BLE001 - không để video kẹt ở trạng thái 'đang đăng'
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
    return (f"Đã chuyển video #{video_id} sang 'cần làm lại câu mở đầu'. Tool chưa tự làm lại: "
            "hãy chạy lại bản thử cho sản phẩm này để có câu mở đầu mới.")
