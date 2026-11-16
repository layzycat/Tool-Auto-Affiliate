import json

import httpx
import pytest
import respx
from PIL import Image

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.faces import FACE_MODEL, generate_face_candidates
from affvid.tts.base import ProviderError


@pytest.fixture
def png_bytes(tmp_path):
    p = tmp_path / "x.png"
    Image.new("RGB", (90, 160), (200, 180, 170)).save(p)
    return p.read_bytes()


@respx.mock
def test_generates_n_candidates_with_fictional_prompt(tmp_path, png_bytes, linh):
    n = 3
    sub = respx.post(f"https://queue.fal.run/{FACE_MODEL}").mock(side_effect=[
        httpx.Response(200, json={"request_id": f"q{i}", "status_url": f"https://queue.fal.run/s/q{i}",
                                  "response_url": f"https://queue.fal.run/r/q{i}"}) for i in range(n)])
    for i in range(n):
        respx.get(f"https://queue.fal.run/s/q{i}").mock(return_value=httpx.Response(200, json={"status": "COMPLETED"}))
        respx.get(f"https://queue.fal.run/r/q{i}").mock(return_value=httpx.Response(
            200, json={"images": [{"url": f"https://cdn.fal/{i}.png"}]}))
        respx.get(f"https://cdn.fal/{i}.png").mock(return_value=httpx.Response(200, content=png_bytes))
    led = CostLedger(tmp_path / "c.jsonl")
    files = generate_face_candidates(linh, n, Settings(_env_file=None, fal_api_key="fk"), tmp_path / "out", led, "r1",
                                     poll_interval=0)
    assert [f.name for f in files] == ["linh_cand_1.png", "linh_cand_2.png", "linh_cand_3.png"]
    assert all(f.exists() for f in files)
    bodies = [json.loads(c.request.content) for c in sub.calls]
    assert len(bodies) == n and len({b["seed"] for b in bodies}) == n
    assert all(linh.look in b["prompt"] and "hư cấu" in b["prompt"] for b in bodies)
    assert [e.item for e in led.entries()] == ["face"] * n


def test_missing_fal_key_raises(tmp_path, linh):
    with pytest.raises(ProviderError, match="FAL_API_KEY"):
        generate_face_candidates(linh, 2, Settings(_env_file=None), tmp_path, CostLedger(tmp_path / "c"), "r1")
