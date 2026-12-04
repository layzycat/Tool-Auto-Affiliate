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
    assert [f.name for f in files] == ["linh_cand_r1_1.png", "linh_cand_r1_2.png", "linh_cand_r1_3.png"]
    assert all(f.exists() for f in files)
    bodies = [json.loads(c.request.content) for c in sub.calls]
    assert len(bodies) == n and len({b["seed"] for b in bodies}) == n
    assert all(linh.look in b["prompt"] and "hư cấu" in b["prompt"] for b in bodies)
    assert [e.item for e in led.entries()] == ["face"] * n


def test_missing_fal_key_raises(tmp_path, linh):
    with pytest.raises(ProviderError, match="FAL_API_KEY"):
        generate_face_candidates(linh, 2, Settings(_env_file=None), tmp_path, CostLedger(tmp_path / "c"), "r1")


@respx.mock
def test_rerun_uses_new_seeds_and_does_not_overwrite(tmp_path, png_bytes, linh):
    def routes(tag):
        respx.post(f"https://queue.fal.run/{FACE_MODEL}").mock(return_value=httpx.Response(200, json={
            "request_id": tag, "status_url": f"https://queue.fal.run/s/{tag}", "response_url": f"https://queue.fal.run/r/{tag}"}))
        respx.get(f"https://queue.fal.run/s/{tag}").mock(return_value=httpx.Response(200, json={"status": "COMPLETED"}))
        respx.get(f"https://queue.fal.run/r/{tag}").mock(return_value=httpx.Response(200, json={"images": [{"url": f"https://cdn.fal/{tag}.png"}]}))
        respx.get(f"https://cdn.fal/{tag}.png").mock(return_value=httpx.Response(200, content=png_bytes))
    s = Settings(_env_file=None, fal_api_key="fk")
    routes("a")
    f1 = generate_face_candidates(linh, 1, s, tmp_path, CostLedger(tmp_path / "c"), "run1", poll_interval=0)
    seed1 = json.loads(respx.routes[0].calls[0].request.content)["seed"]
    respx.clear()
    routes("b")
    f2 = generate_face_candidates(linh, 1, s, tmp_path, CostLedger(tmp_path / "c"), "run2", poll_interval=0)
    seed2 = json.loads(respx.routes[0].calls[0].request.content)["seed"]
    assert seed1 != seed2
    assert f1[0] != f2[0] and f1[0].exists() and f2[0].exists()



def _fake_mflux(calls, make=True, code=0):
    from pathlib import Path

    def run(cmd, env):
        calls.append((cmd, env))
        out = Path(cmd[cmd.index("--output") + 1])
        seeds = cmd[cmd.index("--seed") + 1:cmd.index("--width")]
        if make:
            for sd in seeds:
                Image.new("RGB", (9, 16)).save(out.with_name(f"{out.stem}_seed_{sd}.png"))
        return code, "boom"
    return run


@pytest.mark.parametrize("kw", [{"free_only": True, "fal_api_key": "fk"}, {"face_provider": "local"}])
def test_local_faces_run_mflux_once_for_n_images_at_zero_cost(tmp_path, linh, kw):
    from pathlib import Path
    calls = []
    led = CostLedger(tmp_path / "c.jsonl")
    (tmp_path / "hf" / "hub").mkdir(parents=True)
    s = Settings(_env_file=None, mflux_hf_home=tmp_path / "hf", mflux_model_path=tmp_path / "none", **kw)
    files = generate_face_candidates(linh, 3, s, tmp_path / "out", led, "r1",
                                     runner=_fake_mflux(calls))
    assert len(calls) == 1 and len(files) == 3
    cmd, env = calls[0]
    assert Path(cmd[0]).name == "mflux-generate-z-image-turbo"
    assert cmd[cmd.index("--width") + 1] == "576" and cmd[cmd.index("--height") + 1] == "1024"
    assert len(set(cmd[cmd.index("--seed") + 1:cmd.index("--width")])) == 3
    assert "Fictional person" in cmd[cmd.index("--prompt") + 1]
    assert "--low-ram" in cmd and cmd[cmd.index("-q") + 1] == "8"
    assert env["HF_HOME"] == str(tmp_path / "hf") and env["HF_HUB_OFFLINE"] == "1"
    assert [(e.provider, e.usd) for e in led.entries()] == [("mflux", 0)] * 3


def test_local_faces_failure_raises(tmp_path, linh):
    with pytest.raises(ProviderError, match="mflux"):
        generate_face_candidates(linh, 2, Settings(_env_file=None, free_only=True), tmp_path, CostLedger(tmp_path / "c"),
                                 "r1", runner=_fake_mflux([], make=False, code=1))


def test_local_faces_use_saved_quantized_model_when_present(tmp_path, linh):
    calls = []
    (tmp_path / "q8").mkdir()
    s = Settings(_env_file=None, free_only=True, mflux_model_path=tmp_path / "q8")
    generate_face_candidates(linh, 1, s, tmp_path / "o", CostLedger(tmp_path / "c"), "r1", runner=_fake_mflux(calls))
    cmd = calls[0][0]
    assert cmd[cmd.index("--model") + 1] == str(tmp_path / "q8") and "-q" not in cmd
