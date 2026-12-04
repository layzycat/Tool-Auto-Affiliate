import json
import subprocess

import httpx
import pytest
import respx

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.lipsync import get_lipsync
from affvid.lipsync.fal import FAL_MODEL
from affvid.media import FFMPEG
from affvid.tts.base import ProviderError


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("m")
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=64x96", "-frames:v", "1", str(d / "face.png")], check=True)
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=d=2", str(d / "a.mp3")], check=True)
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=red:s=96x160:d=2", "-f", "lavfi", "-i", "sine=d=2",
                    "-shortest", "-pix_fmt", "yuv420p", str(d / "v.mp4")], check=True)
    return d


def _settings():
    return Settings(_env_file=None, fal_api_key="fk", heygen_api_key="hk")


def _fal_routes(status_seq):
    base = f"https://queue.fal.run/{FAL_MODEL}"
    sub = respx.post(base).mock(return_value=httpx.Response(200, json={
        "request_id": "q1", "status_url": "https://queue.fal.run/s/q1", "response_url": "https://queue.fal.run/r/q1"}))
    respx.get("https://queue.fal.run/s/q1").mock(side_effect=[httpx.Response(200, json={"status": s}) for s in status_seq])
    respx.get("https://queue.fal.run/r/q1").mock(return_value=httpx.Response(200, json={"video": {"url": "https://cdn.fal/v.mp4"}}))
    return sub


@respx.mock
def test_fal_submits_polls_downloads_and_logs_seconds(tmp_path, media):
    sub = _fal_routes(["IN_QUEUE", "COMPLETED"])
    respx.get("https://cdn.fal/v.mp4").mock(return_value=httpx.Response(200, content=(media / "v.mp4").read_bytes()))
    led = CostLedger(tmp_path / "c.jsonl")
    clip = get_lipsync("fal", _settings(), poll_interval=0).animate(media / "face.png", media / "a.mp3", tmp_path / "o.mp4", led, "r1", "intro")
    body = json.loads(sub.calls[0].request.content)
    assert sub.calls[0].request.headers["authorization"] == "Key fk"
    assert body["image_url"].startswith("data:image/png;base64,") and body["audio_url"].startswith("data:audio/mpeg;base64,")
    assert clip.duration_s == pytest.approx(2.0, abs=0.15)
    [e] = led.entries()
    assert (e.provider, e.unit, e.item) == ("fal", "s", "intro") and e.units == pytest.approx(2.0, abs=0.15)


@respx.mock
def test_fal_job_error_raises(tmp_path, media):
    _fal_routes(["FAILED"])
    with pytest.raises(ProviderError, match="fal"):
        get_lipsync("fal", _settings(), poll_interval=0).animate(media / "face.png", media / "a.mp3", tmp_path / "o.mp4", CostLedger(tmp_path / "c"), "r1", "x")


@respx.mock
def test_fal_timeout_raises(tmp_path, media):
    _fal_routes(["IN_PROGRESS"] * 5)
    with pytest.raises(ProviderError, match="quá thời gian"):
        get_lipsync("fal", _settings(), poll_interval=0, timeout_s=0).animate(media / "face.png", media / "a.mp3", tmp_path / "o.mp4", CostLedger(tmp_path / "c"), "r1", "x")


@respx.mock
def test_heygen_uploads_generates_polls_downloads(tmp_path, media):
    respx.post("https://upload.heygen.com/v1/talking_photo").mock(return_value=httpx.Response(200, json={"data": {"talking_photo_id": "tp1"}}))
    respx.post("https://upload.heygen.com/v1/asset").mock(return_value=httpx.Response(200, json={"data": {"id": "au1", "url": "https://h/a.mp3"}}))
    gen = respx.post("https://api.heygen.com/v2/video/generate").mock(return_value=httpx.Response(200, json={"data": {"video_id": "v1"}}))
    respx.get("https://api.heygen.com/v1/video_status.get").mock(side_effect=[
        httpx.Response(200, json={"data": {"status": "processing"}}),
        httpx.Response(200, json={"data": {"status": "completed", "video_url": "https://h/v.mp4"}})])
    respx.get("https://h/v.mp4").mock(return_value=httpx.Response(200, content=(media / "v.mp4").read_bytes()))
    led = CostLedger(tmp_path / "c.jsonl")
    clip = get_lipsync("heygen", _settings(), poll_interval=0).animate(media / "face.png", media / "a.mp3", tmp_path / "o.mp4", led, "r1", "outro")
    vi = json.loads(gen.calls[0].request.content)["video_inputs"][0]
    assert vi["character"]["talking_photo_id"] == "tp1" and vi["voice"]["type"] == "audio"
    assert clip.path.exists() and led.entries()[0].provider == "heygen"


def test_missing_key_raises():
    with pytest.raises(ProviderError, match="HEYGEN_API_KEY"):
        get_lipsync("heygen", Settings(_env_file=None))


def test_default_timeouts_allow_slow_queues():
    from affvid.lipsync.fal import FalLipsync
    from affvid.lipsync.heygen import HeyGenLipsync
    assert FalLipsync("k").timeout_s >= 900 and HeyGenLipsync("k").timeout_s >= 900


def test_still_makes_9x16_video_matching_audio_at_zero_cost(tmp_path, media):
    from affvid.media import probe_duration, probe_size
    led = CostLedger(tmp_path / "c.jsonl")
    clip = get_lipsync("still", Settings(_env_file=None)).animate(media / "face.png", media / "a.mp3",
                                                                  tmp_path / "o.mp4", led, "r1", "intro")
    assert probe_size(clip.path) == (1080, 1920)
    assert abs(clip.duration_s - probe_duration(media / "a.mp3")) < 0.2
    (e,) = led.entries()
    assert e.provider == "still" and e.usd == 0


@pytest.mark.parametrize("name", ["fal", "heygen"])
def test_free_only_blocks_paid_lipsync(name):
    s = Settings(_env_file=None, free_only=True, fal_api_key="fk", heygen_api_key="hk")
    with pytest.raises(ProviderError, match="FREE_ONLY"):
        get_lipsync(name, s)
    assert get_lipsync("still", s).name == "still"
