import json

import httpx
import pytest
import respx
from PIL import Image

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.holding import HOLDING_MODEL, make_holding_image

BASE = f"https://queue.fal.run/{HOLDING_MODEL}"


@pytest.fixture
def kol(tmp_path, linh):
    face = tmp_path / "linh_face.png"
    Image.new("RGB", (60, 100), (200, 170, 160)).save(face)
    return linh.model_copy(update={"face": face})


@pytest.fixture
def png(tmp_path):
    p = tmp_path / "out.png"
    Image.new("RGB", (90, 160), (10, 200, 10)).save(p)
    return p.read_bytes()


def _ok_routes(png):
    sub = respx.post(BASE).mock(return_value=httpx.Response(200, json={
        "request_id": "h1", "status_url": "https://queue.fal.run/s/h1", "response_url": "https://queue.fal.run/r/h1"}))
    respx.get("https://queue.fal.run/s/h1").mock(return_value=httpx.Response(200, json={"status": "COMPLETED"}))
    respx.get("https://queue.fal.run/r/h1").mock(return_value=httpx.Response(200, json={"images": [{"url": "https://cdn.fal/h1.png"}]}))
    respx.get("https://cdn.fal/h1.png").mock(return_value=httpx.Response(200, content=png))
    return sub


@respx.mock
def test_holding_image_created_and_cost_logged(tmp_path, kol, demo_product, png):
    sub = _ok_routes(png)
    led = CostLedger(tmp_path / "c.jsonl")
    out = make_holding_image(kol, demo_product, Settings(_env_file=None, fal_api_key="fk"), tmp_path / "cache", led, "r1", poll_interval=0)
    assert out == tmp_path / "cache" / f"linh_{demo_product.slug}.png" and out.exists()
    body = json.loads(sub.calls[0].request.content)
    assert len(body["image_urls"]) == 2 and all(u.startswith("data:image/") for u in body["image_urls"])
    assert "giữ nguyên gương mặt" in body["prompt"]
    assert [e.item for e in led.entries()] == ["holding:linh"]


@respx.mock
def test_cached_image_reused_without_api_call(tmp_path, kol, demo_product):
    cache = tmp_path / "cache"
    cache.mkdir()
    cached = cache / f"linh_{demo_product.slug}.png"
    cached.write_bytes(b"png")
    route = respx.post(BASE)
    led = CostLedger(tmp_path / "c.jsonl")
    assert make_holding_image(kol, demo_product, Settings(_env_file=None, fal_api_key="fk"), cache, led, "r1") == cached
    assert not route.called and led.entries() == []


@respx.mock
def test_failure_returns_none(tmp_path, kol, demo_product):
    respx.post(BASE).mock(return_value=httpx.Response(500))
    assert make_holding_image(kol, demo_product, Settings(_env_file=None, fal_api_key="fk"), tmp_path / "c", CostLedger(tmp_path / "l"), "r1") is None


def test_missing_key_returns_none(tmp_path, kol, demo_product):
    assert make_holding_image(kol, demo_product, Settings(_env_file=None), tmp_path / "c", CostLedger(tmp_path / "l"), "r1") is None


def test_product_slug_stable_and_ascii(demo_product):
    assert demo_product.slug == demo_product.slug and len(demo_product.slug) == 10 and demo_product.slug.isascii()


@respx.mock
def test_empty_images_returns_none(tmp_path, kol, demo_product):
    respx.post(BASE).mock(return_value=httpx.Response(200, json={
        "request_id": "h2", "status_url": "https://queue.fal.run/s/h2", "response_url": "https://queue.fal.run/r/h2"}))
    respx.get("https://queue.fal.run/s/h2").mock(return_value=httpx.Response(200, json={"status": "COMPLETED"}))
    respx.get("https://queue.fal.run/r/h2").mock(return_value=httpx.Response(200, json={"images": []}))
    assert make_holding_image(kol, demo_product, Settings(_env_file=None, fal_api_key="fk"), tmp_path / "c", CostLedger(tmp_path / "l"), "r1", poll_interval=0) is None


@respx.mock
def test_non_image_body_not_cached(tmp_path, kol, demo_product):
    respx.post(BASE).mock(return_value=httpx.Response(200, json={
        "request_id": "h1", "status_url": "https://queue.fal.run/s/h1", "response_url": "https://queue.fal.run/r/h1"}))
    respx.get("https://queue.fal.run/s/h1").mock(return_value=httpx.Response(200, json={"status": "COMPLETED"}))
    respx.get("https://queue.fal.run/r/h1").mock(return_value=httpx.Response(200, json={"images": [{"url": "https://cdn.fal/h1.png"}]}))
    respx.get("https://cdn.fal/h1.png").mock(return_value=httpx.Response(200, content=b"<html>error</html>"))
    cache = tmp_path / "c"
    assert make_holding_image(kol, demo_product, Settings(_env_file=None, fal_api_key="fk"), cache, CostLedger(tmp_path / "l"), "r1", poll_interval=0) is None
    assert not list(cache.glob("*.png"))


def test_free_only_skips_holding_without_calling_fal(tmp_path):
    import inspect

    from affvid import holding
    from affvid.config import Settings
    s = Settings(_env_file=None, free_only=True, fal_api_key="fk")
    params = list(inspect.signature(holding.make_holding_image).parameters)
    assert params[:3] == ["persona", "product", "settings"]
    # persona/product không được dùng tới khi FREE_ONLY: trả None ngay, không gọi mạng.
    out = holding.make_holding_image(_FakeP(), _FakeProd(), s, tmp_path, None, "r1")
    assert out is None


class _FakeP:
    id = "linh"


class _FakeProd:
    slug = "sp"
