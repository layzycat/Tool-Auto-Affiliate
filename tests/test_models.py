import json

import pytest

from affvid.models import Product


def _write_product(d, images):
    (d / "images").mkdir()
    for n in images:
        (d / "images" / n).write_bytes(b"x")
    (d / "product.json").write_text(json.dumps({
        "name": "Máy xay sinh tố mini", "price_vnd": 199000, "commission_pct": 12.0,
        "highlights": ["Pin sạc USB"], "affiliate_url": "https://s.shopee.vn/abc"}),
        encoding="utf-8")


def test_product_from_dir_reads_json_and_sorted_images(tmp_path):
    _write_product(tmp_path, ["2.jpg", "1.webp"])
    p = Product.from_dir(tmp_path)
    assert p.name == "Máy xay sinh tố mini"
    assert p.price_vnd == 199000
    assert [i.name for i in p.images] == ["1.webp", "2.jpg"]
    assert all(i.is_absolute() for i in p.images)


def test_product_from_dir_without_images_raises(tmp_path):
    _write_product(tmp_path, [])
    with pytest.raises(ValueError, match="không có ảnh"):
        Product.from_dir(tmp_path)
