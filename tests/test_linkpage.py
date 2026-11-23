from affvid.linkpage import build_linkpage
from affvid.store import Store


def test_only_posted_newest_first_escaped(tmp_path):
    st = Store(tmp_path / "a.db")
    ids = []
    for name in ("Máy xay", "Tai nghe <b>\"Pro\"</b> & co", "Chưa đăng"):
        ids.append(st.add_video(run_id="r", kol="linh", product_name=name, affiliate_url=f"https://s.shopee.vn/{len(ids)}",
                                style="gia_soc", tts="fpt", lipsync="fal", path=tmp_path / "v.mp4", cost_vnd=1, holding=False))
    st.set_status(ids[0], "posted", fb_post_id="a")
    st.set_status(ids[1], "posted", fb_post_id="b")
    out = build_linkpage(st, tmp_path / "site")
    html = out.read_text("utf-8")
    assert out.name == "index.html"
    assert "Chưa đăng" not in html and "<b>" not in html and "&lt;b&gt;" in html
    assert html.index(f"Số {ids[1]}") < html.index(f"Số {ids[0]}")
    assert 'rel="nofollow sponsored' in html and "https://s.shopee.vn/0" in html
    assert "tiếp thị liên kết" in html and "nhân vật AI" in html


def test_empty_page(tmp_path):
    html = build_linkpage(Store(tmp_path / "a.db"), tmp_path / "s").read_text("utf-8")
    assert "Chưa có sản phẩm" in html


def test_linkpage_accessible_button_colour_and_focus(tmp_path):
    html = build_linkpage(Store(tmp_path / "a.db"), tmp_path / "s").read_text("utf-8")
    assert "--accent:#c2410c" in html and ":focus-visible" in html and "meta name=\"description\"" in html
    assert 'data-kol="linh"' in html and 'data-kol="minh"' in html

