import subprocess

import httpx
import pytest
import respx

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.media import FFMPEG
from affvid.tts import get_tts
from affvid.tts.base import ProviderError

TEXT = "Một trăm chín mươi chín nghìn đồng mà xịn vậy đó mọi người"


@pytest.fixture(scope="module")
def mp3_bytes(tmp_path_factory):
    p = tmp_path_factory.mktemp("a") / "s.mp3"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=d=1.5", str(p)], check=True)
    return p.read_bytes()


def _settings():
    return Settings(_env_file=None, fpt_api_key="k1", elevenlabs_api_key="k2")


@respx.mock
def test_fpt_posts_text_polls_and_logs_cost(tmp_path, mp3_bytes):
    post = respx.post("https://api.fpt.ai/hmi/tts/v5").mock(return_value=httpx.Response(
        200, json={"async": "https://file.fpt.ai/x.mp3", "error": 0}))
    respx.get("https://file.fpt.ai/x.mp3").mock(side_effect=[
        httpx.Response(404), httpx.Response(200, content=mp3_bytes)])
    led = CostLedger(tmp_path / "c.jsonl")
    clip = get_tts("fpt", _settings(), poll_interval=0).synthesize(TEXT, tmp_path / "o.mp3", led, "r1", "hook")
    assert post.calls[0].request.content.decode("utf-8") == TEXT
    assert clip.path.exists() and clip.duration_s == pytest.approx(1.5, abs=0.1)
    [e] = led.entries()
    assert (e.provider, e.units, e.unit, e.item) == ("fpt", len(TEXT), "chars", "hook")


@respx.mock
def test_elevenlabs_returns_audio_and_logs_cost(tmp_path, mp3_bytes):
    route = respx.post(url__regex=r"https://api\.elevenlabs\.io/v1/text-to-speech/.+").mock(
        return_value=httpx.Response(200, content=mp3_bytes))
    led = CostLedger(tmp_path / "c.jsonl")
    clip = get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", led, "r1", "body")
    req = route.calls[0].request
    assert req.headers["xi-api-key"] == "k2" and TEXT in req.content.decode("utf-8")
    assert clip.duration_s == pytest.approx(1.5, abs=0.1)
    assert led.entries()[0].units == len(TEXT)


@respx.mock
def test_http_error_raises_provider_error(tmp_path):
    respx.post(url__regex=r"https://api\.elevenlabs\.io/.*").mock(return_value=httpx.Response(401))
    with pytest.raises(ProviderError, match="elevenlabs"):
        get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x")


def test_missing_key_raises():
    with pytest.raises(ProviderError, match="FPT_API_KEY"):
        get_tts("fpt", Settings(_env_file=None))


@respx.mock
def test_fpt_uses_given_voice(tmp_path, mp3_bytes):
    post = respx.post("https://api.fpt.ai/hmi/tts/v5").mock(return_value=httpx.Response(
        200, json={"async": "https://file.fpt.ai/y.mp3", "error": 0}))
    respx.get("https://file.fpt.ai/y.mp3").mock(return_value=httpx.Response(200, content=mp3_bytes))
    get_tts("fpt", _settings(), poll_interval=0).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="leminh")
    assert post.calls[0].request.headers["voice"] == "leminh"


@respx.mock
def test_elevenlabs_uses_given_voice_in_url(tmp_path, mp3_bytes):
    route = respx.post("https://api.elevenlabs.io/v1/text-to-speech/VOICE_MINH").mock(
        return_value=httpx.Response(200, content=mp3_bytes))
    get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="VOICE_MINH")
    assert route.called


@respx.mock
def test_elevenlabs_empty_voice_falls_back_to_default(tmp_path, mp3_bytes):
    s = _settings()
    route = respx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{s.elevenlabs_voice_id}").mock(
        return_value=httpx.Response(200, content=mp3_bytes))
    get_tts("elevenlabs", s).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="")
    assert route.called
