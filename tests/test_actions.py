from pathlib import Path

import httpx
import pytest
import respx

from affvid import actions
from affvid.config import Settings
from affvid.store import Store

UP = "https://graph-video.facebook.com/v21.0/PAGE1/videos"
CM = "https://graph.facebook.com/v21.0/VID9/comments"


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path / "a.db")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"mp4")
    vid = store.add_video(run_id="r1", kol="linh", product_name="Máy xay mini", affiliate_url="https://s.shopee.vn/abc",
                          style="gia_soc", tts="fpt", lipsync="fal", path=video, cost_vnd=7000, holding=True)
    return store, vid


FB = Settings(_env_file=None, fb_page_id="PAGE1", fb_page_token="TOK")


@respx.mock
def test_approve_posts_to_facebook_with_link_comment(env):
    store, vid = env
    up = respx.post(UP).mock(return_value=httpx.Response(200, json={"id": "VID9"}))
    cm = respx.post(CM).mock(return_value=httpx.Response(200, json={"id": "C1"}))
    msg = actions.approve(store, FB, vid)
    assert store.get(vid).status == "posted" and store.get(vid).fb_post_id == "VID9"
    assert "Đã đăng" in msg
    body = up.calls[0].request.content.decode("utf-8", "ignore")
    assert "Nội dung do AI tạo" in body and "tiếp thị liên kết" in body
    from urllib.parse import parse_qs
    assert "https://s.shopee.vn/abc" in parse_qs(cm.calls[0].request.content.decode())["message"][0]


@respx.mock
def test_approve_twice_posts_once(env):
    store, vid = env
    up = respx.post(UP).mock(return_value=httpx.Response(200, json={"id": "VID9"}))
    respx.post(CM).mock(return_value=httpx.Response(200, json={"id": "C1"}))
    actions.approve(store, FB, vid)
    assert "đã đăng rồi" in actions.approve(store, FB, vid)
    assert up.call_count == 1


@respx.mock
def test_facebook_error_keeps_approved(env):
    store, vid = env
    respx.post(UP).mock(return_value=httpx.Response(401, json={"error": {"message": "token expired"}}))
    msg = actions.approve(store, FB, vid)
    row = store.get(vid)
    assert row.status == "approved" and "facebook" in row.error and "lỗi" in msg.lower()


def test_without_facebook_config_manual_post(env):
    store, vid = env
    msg = actions.approve(store, Settings(_env_file=None), vid)
    assert store.get(vid).status == "approved" and "Đăng tay" in msg and "v.mp4" in msg


def test_reject_and_redo(env):
    store, vid = env
    actions.reject(store, vid)
    assert store.get(vid).status == "rejected"
    actions.request_redo(store, vid)
    assert store.get(vid).status == "redo"


def test_unknown_id(env):
    store, _ = env
    assert "Không tìm thấy" in actions.approve(store, FB, 999)
    assert "Không tìm thấy" in actions.reject(store, 999)


@respx.mock
def test_comment_failure_marks_posted_to_avoid_duplicate(env):
    store, vid = env
    up = respx.post(UP).mock(return_value=httpx.Response(200, json={"id": "VID9"}))
    respx.post(CM).mock(return_value=httpx.Response(500))
    msg = actions.approve(store, FB, vid)
    row = store.get(vid)
    assert row.status == "posted" and row.fb_post_id == "VID9" and "bình luận" in msg
    actions.approve(store, FB, vid)
    assert up.call_count == 1


def test_concurrent_approves_post_once(env, monkeypatch):
    import threading
    import time
    store, vid = env
    calls = []

    def slow_post(*a, **k):
        calls.append(1)
        time.sleep(0.3)
        return "VID9"
    monkeypatch.setattr(actions.facebook, "post_video", slow_post)
    msgs = []
    ts = [threading.Thread(target=lambda: msgs.append(actions.approve(store, FB, vid))) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(calls) == 1 and store.get(vid).status == "posted"
    assert any("đang đăng" in m or "đã đăng rồi" in m for m in msgs)


def test_second_variant_same_day_not_auto_posted(env, monkeypatch, tmp_path):
    store, vid = env
    other = store.add_video(run_id="r1", kol="linh", product_name="Máy xay mini", affiliate_url="https://s.shopee.vn/abc",
                            style="so_sanh", tts="fpt", lipsync="fal", path=store.get(vid).path, cost_vnd=7000, holding=True)
    monkeypatch.setattr(actions.facebook, "post_video", lambda *a, **k: "VIDX")
    actions.approve(store, FB, vid)
    msg = actions.approve(store, FB, other)
    assert store.get(other).status == "approved" and "ngày mai" in msg


def test_redo_message_is_honest(env):
    store, vid = env
    msg = actions.request_redo(store, vid)
    assert "chưa tự làm lại" in msg


def test_caption_uses_kol_audience(env):
    store, vid = env
    row = store.get(vid).model_copy(update={"kol": "minh"})
    assert "anh em" in actions.caption_for(row) and "Minh" in actions.caption_for(row)


@respx.mock
def test_facebook_unexpected_success_body_is_provider_error(env):
    store, vid = env
    respx.post(UP).mock(return_value=httpx.Response(200, json={"unexpected": True}))
    msg = actions.approve(store, FB, vid)
    assert store.get(vid).status == "approved" and "lỗi" in msg.lower()


def test_unexpected_error_during_post_releases_claim(env, monkeypatch):
    store, vid = env
    def boom(*a, **k):
        raise FileNotFoundError("mất file video")
    monkeypatch.setattr(actions.facebook, "post_video", boom)
    msg = actions.approve(store, FB, vid)
    assert store.get(vid).status == "approved" and "mất file" in msg
