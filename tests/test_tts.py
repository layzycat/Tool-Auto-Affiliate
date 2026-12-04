import base64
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


def _el_json(mp3_bytes, text=TEXT):
    chars = list(text)
    return {"audio_base64": base64.b64encode(mp3_bytes).decode(),
            "alignment": {"characters": chars,
                          "character_start_times_seconds": [i * 0.05 for i in range(len(chars))],
                          "character_end_times_seconds": [i * 0.05 + 0.05 for i in range(len(chars))]}}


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
        return_value=httpx.Response(200, json=_el_json(mp3_bytes)))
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
    route = respx.post("https://api.elevenlabs.io/v1/text-to-speech/VOICE_MINH/with-timestamps").mock(
        return_value=httpx.Response(200, json=_el_json(mp3_bytes)))
    get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="VOICE_MINH")
    assert route.called


@respx.mock
def test_elevenlabs_empty_voice_falls_back_to_default(tmp_path, mp3_bytes):
    s = _settings()
    route = respx.post(f"https://api.elevenlabs.io/v1/text-to-speech/{s.elevenlabs_voice_id}/with-timestamps").mock(
        return_value=httpx.Response(200, json=_el_json(mp3_bytes)))
    get_tts("elevenlabs", s).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="")
    assert route.called


@respx.mock
def test_elevenlabs_with_timestamps_sets_words(tmp_path, mp3_bytes):
    respx.post(url__regex=r".*/with-timestamps").mock(return_value=httpx.Response(200, json=_el_json(mp3_bytes)))
    clip = get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x")
    assert clip.path.read_bytes() == mp3_bytes
    assert clip.words and clip.words[0].text == "Một" and len(clip.words) == len(TEXT.split())


@respx.mock
def test_fpt_has_no_word_times(tmp_path, mp3_bytes):
    respx.post("https://api.fpt.ai/hmi/tts/v5").mock(return_value=httpx.Response(200, json={"async": "https://file.fpt.ai/z.mp3", "error": 0}))
    respx.get("https://file.fpt.ai/z.mp3").mock(return_value=httpx.Response(200, content=mp3_bytes))
    clip = get_tts("fpt", _settings(), poll_interval=0).synthesize(TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x")
    assert clip.words is None


@respx.mock
def test_elevenlabs_cost_recorded_even_if_body_unexpected(tmp_path):
    respx.post(url__regex=r".*/with-timestamps").mock(return_value=httpx.Response(200, json={"weird": 1}))
    led = CostLedger(tmp_path / "c.jsonl")
    with pytest.raises(ProviderError):
        get_tts("elevenlabs", _settings()).synthesize(TEXT, tmp_path / "o.mp3", led, "r1", "x")
    assert len(led.entries()) == 1


# --- KorvaTTS (mock: không tải model 419 MB thật) ---

def _fake_korvatts(monkeypatch):
    import math
    import struct
    import sys
    import types
    import wave

    calls = {}

    class FakeTTS:
        def synthesize(self, text, voice, lang, total_steps=32, speed=1.05):
            calls["voice"] = voice
            calls["lang"] = lang
            return b"fake-wav", 1.0

        def save_audio(self, wav, path):
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(22050)
                frames = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 22050)))
                                  for i in range(22050))
                w.writeframes(frames)

    mod = types.ModuleType("korvatts")
    mod.TTS = FakeTTS
    monkeypatch.setitem(sys.modules, "korvatts", mod)
    return calls


def test_korva_writes_mp3_and_logs_zero_cost(tmp_path, monkeypatch):
    calls = _fake_korvatts(monkeypatch)
    led = CostLedger(tmp_path / "c.jsonl")
    # Korva không cần API key.
    clip = get_tts("korva", Settings(_env_file=None)).synthesize(
        TEXT, tmp_path / "o.mp3", led, "r1", "hook")
    assert clip.path.exists() and clip.duration_s == pytest.approx(1.0, abs=0.1)
    assert clip.words is None
    [e] = led.entries()
    assert (e.provider, e.units, e.unit, e.usd) == ("korva", len(TEXT), "chars", 0)
    assert calls["voice"] == "khanh_vy" and calls["lang"] == "vi"


def test_korva_uses_given_voice(tmp_path, monkeypatch):
    calls = _fake_korvatts(monkeypatch)
    get_tts("korva", Settings(_env_file=None)).synthesize(
        TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x", voice="hoang_nam")
    assert calls["voice"] == "hoang_nam"


def test_korva_missing_package_raises_provider_error(tmp_path, monkeypatch):
    import sys
    monkeypatch.delitem(sys.modules, "korvatts", raising=False)
    with pytest.raises(ProviderError, match="korva"):
        get_tts("korva", Settings(_env_file=None)).synthesize(
            TEXT, tmp_path / "o.mp3", CostLedger(tmp_path / "c"), "r1", "x")


@pytest.mark.parametrize("name", ["fpt", "elevenlabs"])
def test_free_only_blocks_paid_tts(name):
    s = Settings(_env_file=None, free_only=True, fpt_api_key="k", elevenlabs_api_key="k")
    with pytest.raises(ProviderError, match="FREE_ONLY"):
        get_tts(name, s)
