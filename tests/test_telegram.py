import json

import httpx
import pytest
import respx

from affvid.config import Settings
from affvid.store import Store
from affvid.telegram import Telegram, handle_update, notify_new_videos

API = "https://api.telegram.org/botTOK"
S = Settings(_env_file=None, telegram_bot_token="TOK", telegram_chat_id="42")


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path / "a.db")
    v = tmp_path / "v.mp4"
    v.write_bytes(b"mp4")
    vid = store.add_video(run_id="r1", kol="minh", product_name="Tai nghe <Pro>", affiliate_url="https://s.shopee.vn/t",
                          style="so_sanh", tts="fpt", lipsync="fal", path=v, cost_vnd=7540, holding=False)
    return store, vid, Telegram("TOK", "42")


def _cb(chat, data, cid="cb1"):
    return {"update_id": 1, "callback_query": {"id": cid, "data": data, "message": {"chat": {"id": chat}}}}


def _msg(chat, text):
    return {"update_id": 2, "message": {"chat": {"id": chat}, "text": text}}


@respx.mock
def test_send_video_has_three_buttons(env):
    store, vid, tg = env
    route = respx.post(f"{API}/sendVideo").mock(return_value=httpx.Response(200, json={"ok": True}))
    tg.send_video(store.get(vid))
    body = route.calls[0].request.content.decode("utf-8", "ignore")
    markup = json.loads(body.split('name="reply_markup"')[1].split("\r\n\r\n", 1)[1].split("\r\n--")[0])
    datas = [b["callback_data"] for row in markup["inline_keyboard"] for b in row]
    assert datas == [f"approve:{vid}", f"reject:{vid}", f"redo:{vid}"]
    assert "Minh" in body and "7.540" in body


@respx.mock
def test_callback_approve_calls_actions(env):
    store, vid, tg = env
    respx.post(f"{API}/answerCallbackQuery").mock(return_value=httpx.Response(200, json={"ok": True}))
    sent = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True}))
    handle_update(_cb(42, f"approve:{vid}"), tg, store, S)
    assert store.get(vid).status == "approved"
    assert "Đăng tay" in json.loads(sent.calls[0].request.content)["text"]


@respx.mock
def test_callback_reject_and_redo(env):
    store, vid, tg = env
    respx.post(f"{API}/answerCallbackQuery").mock(return_value=httpx.Response(200, json={"ok": True}))
    respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True}))
    handle_update(_cb(42, f"reject:{vid}"), tg, store, S)
    assert store.get(vid).status == "rejected"
    handle_update(_cb(42, f"redo:{vid}"), tg, store, S)
    assert store.get(vid).status == "redo"


@respx.mock
def test_stranger_is_ignored(env):
    store, vid, tg = env
    any_call = respx.route(host="api.telegram.org").mock(return_value=httpx.Response(200, json={"ok": True}))
    handle_update(_cb(999, f"approve:{vid}"), tg, store, S)
    handle_update(_msg(999, "/cho"), tg, store, S)
    assert store.get(vid).status == "pending" and not any_call.called


@respx.mock
def test_cho_resends_pending(env):
    store, vid, tg = env
    route = respx.post(f"{API}/sendVideo").mock(return_value=httpx.Response(200, json={"ok": True}))
    handle_update(_msg(42, "/cho"), tg, store, S)
    assert route.call_count == 1


@respx.mock
def test_notify_each_video_once(env):
    store, vid, tg = env
    route = respx.post(f"{API}/sendVideo").mock(return_value=httpx.Response(200, json={"ok": True}))
    notify_new_videos(tg, store)
    notify_new_videos(tg, store)
    assert route.call_count == 1


@respx.mock
def test_get_updates(env):
    _, _, tg = env
    respx.get(f"{API}/getUpdates").mock(return_value=httpx.Response(200, json={"ok": True, "result": [{"update_id": 7}]}))
    assert tg.get_updates(0) == [{"update_id": 7}]


@respx.mock
def test_missing_file_does_not_block_other_videos(env, tmp_path):
    store, vid, tg = env
    store.get(vid).path.unlink()
    ok_file = tmp_path / "ok.mp4"
    ok_file.write_bytes(b"x")
    other = store.add_video(run_id="r1", kol="linh", product_name="B", affiliate_url="u", style="gia_soc", tts="fpt",
                            lipsync="fal", path=ok_file, cost_vnd=1, holding=False)
    respx.post(f"{API}/sendVideo").mock(return_value=httpx.Response(200, json={"ok": True}))
    respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True}))
    notify_new_videos(tg, store)
    assert [v.id for v in store.unnotified()] == [vid]       # video lỗi chưa đánh dấu, video tốt đã gửi
    assert other not in [v.id for v in store.unnotified()]


@respx.mock
def test_failed_send_not_marked_notified(env):
    store, vid, tg = env
    respx.post(f"{API}/sendVideo").mock(return_value=httpx.Response(413, json={"ok": False}))
    notify_new_videos(tg, store)
    assert [v.id for v in store.unnotified()] == [vid]


def test_bot_step_survives_handler_error(env, monkeypatch):
    from affvid import bot
    store, _, tg = env
    monkeypatch.setattr(tg, "get_updates", lambda offset: [{"update_id": 5, "message": {"chat": {"id": 42}, "text": "/cho"}}])
    monkeypatch.setattr(bot, "handle_update", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(bot, "notify_new_videos", lambda *a: None)
    assert bot.step(tg, store, S, 0) == 6


def test_get_updates_not_ok_raises(env):
    import respx as _r
    _, _, tg = env
    with _r.mock:
        _r.get(f"{API}/getUpdates").mock(return_value=httpx.Response(409, json={"ok": False, "description": "Conflict"}))
        with pytest.raises(RuntimeError, match="Conflict"):
            tg.get_updates(0)
