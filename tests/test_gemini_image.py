from types import SimpleNamespace

import pytest
from PIL import Image

from affvid.gemini_image import IMAGE_MODEL, GeminiImage
from affvid.tts.base import ProviderError


def _resp(data: bytes | None, finish="STOP"):
    parts = [SimpleNamespace(inline_data=None, text="ok")]
    if data is not None:
        parts.append(SimpleNamespace(inline_data=SimpleNamespace(data=data, mime_type="image/png"), text=None))
    return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts), finish_reason=finish)],
                           prompt_feedback=None)


def test_create_sends_prompt_images_and_9x16(tmp_path):
    img = tmp_path / "face.png"
    Image.new("RGB", (9, 16), (1, 2, 3)).save(img)
    calls = []

    def gen(**kw):
        calls.append(kw)
        return _resp(b"PNGDATA")

    out = GeminiImage("k", generate=gen).create("vẽ chân dung", [img])
    assert out == b"PNGDATA"
    kw = calls[0]
    assert kw["model"] == IMAGE_MODEL
    assert kw["contents"][-1] == "vẽ chân dung"
    assert kw["contents"][0].inline_data.mime_type == "image/png"
    assert kw["config"].response_modalities == ["IMAGE"]
    assert kw["config"].image_config.aspect_ratio == "9:16"


def test_no_image_in_response_raises_with_reason():
    with pytest.raises(ProviderError, match="IMAGE_SAFETY"):
        GeminiImage("k", generate=lambda **kw: _resp(None, finish="IMAGE_SAFETY")).create("x")


def test_real_client_is_kept_alive():
    gi = GeminiImage("k")
    assert gi._client is not None and gi._generate.__self__ is gi._client.models
