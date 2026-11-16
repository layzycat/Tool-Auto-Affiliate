import subprocess

import pytest
from PIL import Image

from affvid.compose import build_subtitles, compose_video, wrap_title
from affvid.media import FFMPEG, probe_duration, probe_size
from affvid.models import AudioClip, Script, VideoClip

SCRIPT = Script(hook="Máy xay sinh tố siêu rẻ ở đây. Xem ngay nhé mọi người!",
                body="Cối ba trăm tám mươi mi li lít. Sạc USB rất tiện, mang đi làm thoải mái.",
                cta="Link ở bình luận nha.", hook_style="gia_soc", title_text="Máy xay mini 199k")


def _run(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], check=True)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("m")
    for name, dur in (("intro", 6), ("outro", 4)):
        _run("-f", "lavfi", "-i", f"color=gray:s=96x160:d={dur}", "-f", "lavfi", "-i", f"sine=d={dur}",
             "-shortest", "-pix_fmt", "yuv420p", d / f"{name}.mp4")
    _run("-f", "lavfi", "-i", "sine=d=15", d / "body.mp3")
    Image.new("RGB", (1600, 900), (230, 120, 30)).save(d / "1.jpg")
    Image.new("RGB", (500, 700), (40, 180, 60)).save(d / "2.png")
    Image.new("RGB", (800, 800), (40, 60, 200)).save(d / "3.webp")
    cut = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
    cut.paste((200, 30, 30, 255), (300, 300, 500, 500))
    cut.save(d / "4.png")
    _run("-f", "lavfi", "-i", "color=gray:s=96x160:d=6", "-pix_fmt", "yuv420p", d / "silent_intro.mp4")
    _run("-f", "lavfi", "-i", "sine=d=6", d / "hook.mp3")
    return d


@pytest.fixture(scope="module")
def composed(media, tmp_path_factory):
    from pathlib import Path
    font = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "BeVietnamPro-Bold.ttf"
    out = tmp_path_factory.mktemp("o") / "final.mp4"
    return compose_video(SCRIPT, VideoClip(path=media / "intro.mp4", duration_s=6.0),
                         AudioClip(path=media / "body.mp3", duration_s=15.0),
                         VideoClip(path=media / "outro.mp4", duration_s=4.0),
                         [media / "1.jpg", media / "2.png", media / "3.webp", media / "4.png"], out, font)


def test_output_is_1080x1920_and_duration_matches(composed):
    assert probe_size(composed.path) == (1080, 1920)
    assert abs(probe_duration(composed.path) - 25.0) < 0.3
    assert abs(composed.duration_s - 25.0) < 0.3


@pytest.mark.parametrize("t", [8.0, 11.5, 15.5, 19.0])  # ảnh ngang, dọc hẹp, vuông, PNG trong suốt
def test_mixed_aspect_images_fill_frame(composed, tmp_path, t):
    png = tmp_path / "f.png"
    _run("-ss", t, "-i", composed.path, "-frames:v", "1", png)
    im = Image.open(png).convert("L")
    w, h = im.size
    for xy in [(5, 5), (w - 6, 5), (5, h - 6), (w - 6, h - 6)]:
        assert im.getpixel(xy) > 10, f"góc {xy} đen ở giây {t}"


def test_subtitles_keep_vietnamese_diacritics(tmp_path, font):
    ass = build_subtitles(SCRIPT, (6.0, 15.0, 4.0), tmp_path / "s.ass", font)
    text = ass.read_text("utf-8").replace(r"\N", " ")
    assert "Máy xay sinh tố siêu rẻ ở đây" in text
    assert "Be Vietnam Pro" in text


def test_subtitle_cues_cover_whole_video_in_order(tmp_path, font):
    ass = build_subtitles(SCRIPT, (6.0, 15.0, 4.0), tmp_path / "s.ass", font)
    cues = [l for l in ass.read_text("utf-8").splitlines() if l.startswith("Dialogue:") and ",Sub," in l]
    starts = [l.split(",")[1] for l in cues]
    assert starts[0] == "0:00:00.00" and starts == sorted(starts)
    assert cues[-1].split(",")[2] == "0:00:25.00"


def test_long_title_wrapped_to_two_lines():
    t = wrap_title("x" * 90)
    assert t.count("\n") == 1 and t.endswith("…")
    assert all(len(line) <= 22 for line in t.split("\n"))


def test_title_wraps_on_words():
    assert wrap_title("Máy xay sinh tố cầm tay mini sạc USB") == "Máy xay sinh tố cầm\ntay mini sạc USB"
    assert wrap_title("Máy xay mini 199k") == "Máy xay mini 199k"


def test_avatar_clip_without_audio_uses_tts_audio(media, tmp_path, font):
    v = compose_video(SCRIPT, VideoClip(path=media / "silent_intro.mp4", duration_s=6.0),
                      AudioClip(path=media / "body.mp3", duration_s=15.0),
                      VideoClip(path=media / "outro.mp4", duration_s=4.0), [media / "1.jpg"], tmp_path / "o.mp4", font,
                      intro_audio=AudioClip(path=media / "hook.mp3", duration_s=6.0))
    assert abs(probe_duration(v.path) - 25.0) < 0.3
