"""Đăng video lên Facebook Page qua Graph API, link affiliate ở bình luận đầu tiên."""
from __future__ import annotations

from pathlib import Path

import httpx

from affvid.tts.base import ProviderError

API = "v21.0"


def post_video(page_id: str, token: str, video: Path, description: str, first_comment: str) -> str:
    try:
        with Path(video).open("rb") as f:
            r = httpx.post(f"https://graph-video.facebook.com/{API}/{page_id}/videos",
                           data={"description": description, "access_token": token},
                           files={"source": (Path(video).name, f, "video/mp4")}, timeout=600)
        if r.status_code >= 400:
            raise ProviderError(f"facebook: đăng video lỗi HTTP {r.status_code} {r.text[:200]}")
        try:
            video_id = str(r.json()["id"])
        except (KeyError, ValueError, TypeError) as e:
            raise ProviderError(f"facebook: phản hồi không như mong đợi {r.text[:200]}") from e
        c = httpx.post(f"https://graph.facebook.com/{API}/{video_id}/comments",
                       data={"message": first_comment, "access_token": token}, timeout=60)
        if c.status_code >= 400:
            err = ProviderError(f"facebook: đã đăng video {video_id} nhưng bình luận link lỗi HTTP {c.status_code}")
            err.video_id = video_id  # video đã lên Page, không được đăng lại
            raise err
        return video_id
    except httpx.HTTPError as e:
        raise ProviderError(f"facebook: lỗi mạng {e}") from e
