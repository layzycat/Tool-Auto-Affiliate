import pytest
from fastapi.testclient import TestClient

from affvid.config import Settings
from affvid.store import Store
from affvid.web import create_app

S = Settings(_env_file=None, web_domain="app.example.vn", web_allowed_email="me@example.vn")


@pytest.fixture
def env(tmp_path):
    store = Store(tmp_path / "a.db")
    v = tmp_path / "v.mp4"
    v.write_bytes(b"mp4data")
    vid = store.add_video(run_id="r", kol="linh", product_name="Máy <script>alert(1)</script> xay", affiliate_url="https://s.shopee.vn/x",
                          style="gia_soc", tts="fpt", lipsync="fal", path=v, cost_vnd=7540, holding=True)
    return store, vid, TestClient(create_app(store, S), base_url="http://localhost")


def test_queue_lists_pending_escaped(env):
    store, vid, c = env
    r = c.get("/")
    assert r.status_code == 200 and f"/media/{vid}" in r.text
    assert "<script>alert(1)</script>" not in r.text and "&lt;script&gt;" in r.text


def test_approve_via_web(env):
    store, vid, c = env
    r = c.post(f"/videos/{vid}/approve", follow_redirects=False)
    assert r.status_code == 303 and store.get(vid).status == "approved"
    assert "Đăng tay" in c.get(r.headers["location"]).text


def test_reject_and_redo_via_web(env):
    store, vid, c = env
    c.post(f"/videos/{vid}/reject")
    assert store.get(vid).status == "rejected"
    c.post(f"/videos/{vid}/redo")
    assert store.get(vid).status == "redo"


def test_access_checks_on_domain(env):
    store, _, _ = env
    app = create_app(store, S)            # chưa cấu hình CF_ACCESS_AUD → qua tên miền luôn bị chặn
    c = TestClient(app, base_url="http://app.example.vn")
    assert c.get("/").status_code == 403
    assert c.get("/", headers={"Cf-Access-Authenticated-User-Email": "me@example.vn"}).status_code == 403
    assert TestClient(app, base_url="http://evil.com").get("/").status_code == 403
    assert TestClient(app, base_url="http://127.0.0.1:8787").get("/").status_code == 200


def test_media(env):
    _, vid, c = env
    assert c.get(f"/media/{vid}").content == b"mp4data"
    assert c.get("/media/999").status_code == 404


def test_stats_form_and_page(env):
    store, vid, c = env
    store.add_cost("r", "x", 312000, at="2026-11-16T00:00:00")
    r = c.post("/stats", data={"video_id": vid, "platform": "facebook", "date": "2026-11-16", "views": 1900,
                               "clicks": 40, "orders": 3, "commission_vnd": 45000})
    assert r.status_code == 200
    page = c.get("/stats").text
    assert "1.900" in page and "45.000 đ" in page and "Linh" in page


def test_cross_site_post_blocked(env):
    store, vid, c = env
    r = c.post(f"/videos/{vid}/reject", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and store.get(vid).status == "pending"
    r = c.post(f"/videos/{vid}/reject", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403
    assert c.post(f"/videos/{vid}/reject", headers={"Origin": "http://localhost"}).status_code in (200, 303)


def test_tunnel_traffic_never_treated_as_local(env):
    store, _, _ = env
    c = TestClient(create_app(store, S), base_url="http://localhost")
    assert c.get("/", headers={"Cf-Ray": "abc"}).status_code == 403
    assert c.get("/", headers={"Cf-Connecting-IP": "1.2.3.4"}).status_code == 403


def _jwt_setup():
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class FakeJwks:
        def get_signing_key_from_jwt(self, token):
            return type("K", (), {"key": key.public_key()})()
    def make(email, aud="AUD1"):
        return jwt.encode({"email": email, "aud": aud, "iss": "https://team.cloudflareaccess.com"}, key, algorithm="RS256")
    return FakeJwks(), make


def test_jwt_required_when_configured(env):
    store, _, _ = env
    jwks, make = _jwt_setup()
    s = Settings(_env_file=None, web_domain="app.example.vn", web_allowed_email="me@example.vn",
                 cf_access_team_domain="team.cloudflareaccess.com", cf_access_aud="AUD1")
    c = TestClient(create_app(store, s, jwks_client=jwks), base_url="http://app.example.vn")
    hdr = {"Cf-Access-Authenticated-User-Email": "me@example.vn"}
    assert c.get("/", headers=hdr).status_code == 403                                   # thiếu token
    assert c.get("/", headers={**hdr, "Cf-Access-Jwt-Assertion": make("me@example.vn")}).status_code == 200
    assert c.get("/", headers={**hdr, "Cf-Access-Jwt-Assertion": make("x@y.vn")}).status_code == 403
    assert c.get("/", headers={**hdr, "Cf-Access-Jwt-Assertion": make("me@example.vn", aud="OTHER")}).status_code == 403


def test_web_has_focus_ring_and_no_emoji_buttons(env):
    _, vid, c = env
    html = c.get("/").text
    assert ":focus-visible" in html and "button:active" in html
    assert "✅" not in html and "❌" not in html and "🔄" not in html
    assert ">Đăng<" in html and ">Bỏ<" in html


def test_web_filters_copykit_poster_and_kols(env):
    store, vid, c = env
    r = c.get("/")
    assert f"id=\"cap-{vid}\"" in r.text and f"id=\"cmt-{vid}\"" in r.text
    assert f"download=\"video-{vid}-linh.mp4\"" in r.text
    assert 'data-theme-set="system"' in r.text and 'data-theme-set="light"' in r.text and 'data-theme-set="dark"' in r.text
    poster = c.get(f"/poster/{vid}.svg")
    assert poster.status_code == 200 and "image/svg+xml" in poster.headers["content-type"]
    assert f"#{vid}" in poster.text
    kols = c.get("/kols")
    assert kols.status_code == 200 and "Linh" in kols.text and "Minh" in kols.text
    assert "Linh soi kỹ rồi mới dám chỉ nha" in kols.text
    store.set_status(vid, "rejected")
    assert f"/media/{vid}" not in c.get("/?status=queue").text
    assert f"/media/{vid}" in c.get("/?status=rejected").text
    assert f"/media/{vid}" in c.get("/?status=all&kol=linh").text
    assert f"/media/{vid}" not in c.get("/?status=all&kol=minh").text

