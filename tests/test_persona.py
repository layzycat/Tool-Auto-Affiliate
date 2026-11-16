import shutil

import pytest

from affvid.persona import KOL_DIR, load_all, load_persona


def test_load_linh_matches_spec():
    p = load_persona("linh")
    assert (p.name, p.age, p.gender, p.self_ref, p.audience_ref) == ("Linh", 22, "nu", "Linh", "mọi người")
    assert p.catchphrase == "Linh soi kỹ rồi mới dám chỉ nha"
    assert "mỹ phẩm" in p.categories and p.voices["fpt"] == "banmai"
    assert p.face.is_absolute() and p.face.name == "linh_face.png"


def test_load_minh_matches_spec():
    p = load_persona("minh")
    assert (p.name, p.age, p.gender, p.self_ref, p.audience_ref) == ("Minh", 25, "nam", "Minh", "anh em")
    assert p.catchphrase == "Minh so giá giúp anh em rồi đây"
    assert "đồ điện tử" in p.categories and p.voices["fpt"] == "leminh"


def test_load_all_returns_both_sorted():
    assert [p.id for p in load_all()] == ["linh", "minh"]


def test_unknown_kol_raises():
    with pytest.raises(ValueError, match="Không có KOL"):
        load_persona("lan")


def test_require_face_missing_gives_clear_message(tmp_path):
    shutil.copy(KOL_DIR / "linh.toml", tmp_path / "linh.toml")
    with pytest.raises(FileNotFoundError, match="Chưa có ảnh gương mặt của Linh"):
        load_persona("linh", tmp_path).require_face()
