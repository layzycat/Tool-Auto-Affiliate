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


import re as _re  # noqa: E402

from affvid.compose import build_dynamic_subtitles  # noqa: E402
from affvid.models import Word  # noqa: E402

DYN = Script(hook="Máy xay siêu rẻ đây mọi người.", body="Chỉ một trăm chín mươi chín nghìn, sạc USB rất tiện.",
             cta="Link ở bình luận nha.", hook_style="gia_soc", title_text="Máy xay 199k",
             highlights=["một trăm chín mươi chín nghìn"])


def _events(path):
    return [l for l in path.read_text("utf-8").splitlines() if l.startswith("Dialogue:") and ",Sub," in l]


def _plain(ev):
    return _re.sub(r"\{[^}]*\}", "", ev.split(",", 9)[9]).replace(r"\N", " ")


def test_dynamic_subs_one_event_per_word_contiguous(tmp_path, font):
    out = build_dynamic_subtitles(DYN, [(DYN.hook, 3.0, None), (DYN.body, 6.0, None), (DYN.cta, 2.0, None)], tmp_path / "d.ass", font)
    ev = _events(out)
    n_words = sum(len(t.split()) for t in (DYN.hook, DYN.body, DYN.cta))
    assert len(ev) == n_words
    assert ev[0].split(",")[1] == "0:00:00.00" and ev[-1].split(",")[2] == "0:00:11.00"
    assert all(a.split(",")[2] == b.split(",")[1] for a, b in zip(ev, ev[1:]))


def test_current_word_highlighted(tmp_path, font):
    out = build_dynamic_subtitles(DYN, [(DYN.hook, 3.0, None), (DYN.body, 6.0, None), (DYN.cta, 2.0, None)], tmp_path / "d.ass", font)
    assert r"{\c&H0000F0FF&}xay" in _events(out)[1]


def test_highlight_phrase_colored(tmp_path, font):
    out = build_dynamic_subtitles(DYN, [(DYN.hook, 3.0, None), (DYN.body, 6.0, None), (DYN.cta, 2.0, None)], tmp_path / "d.ass", font)
    for e in _events(out):
        if "trăm" in _plain(e):
            assert _re.search(r"\{\\c&H0000FF7F&[^}]*\}trăm", e)


def test_groups_max_three_words_and_fit_width(tmp_path, font):
    out = build_dynamic_subtitles(DYN, [(DYN.hook, 3.0, None), (DYN.body, 6.0, None), (DYN.cta, 2.0, None)], tmp_path / "d.ass", font)
    for e in _events(out):
        g = _plain(e).split()
        assert len(g) <= 3 and (len(" ".join(g)) <= 22 or len(g) == 1)


def test_provider_word_times_used(tmp_path, font):
    words = [Word(text=w, start=i * 0.5, end=i * 0.5 + 0.4) for i, w in enumerate(DYN.hook.split())]
    out = build_dynamic_subtitles(DYN, [(DYN.hook, 3.5, words), (DYN.body, 6.0, None), (DYN.cta, 2.0, None)], tmp_path / "d.ass", font)
    assert _events(out)[1].split(",")[1] == "0:00:00.50"
