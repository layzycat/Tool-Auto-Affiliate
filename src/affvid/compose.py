"""Ghép video 9:16: avatar (đầu/cuối) + ảnh sản phẩm (giữa) + phụ đề, bằng FFmpeg."""
from __future__ import annotations

import random
import re
import subprocess
import unicodedata
from pathlib import Path

from PIL import Image

from affvid.media import FFMPEG, probe_duration
from affvid.models import AudioClip, Script, VideoClip, Word
from affvid.timing import PUNCT, estimate_word_times

W, H, FPS = 1080, 1920, 30
LINE = 22          # ký tự tối đa mỗi dòng
FONT_NAME = "Be Vietnam Pro"


def _wrap_words(text: str, width: int = LINE) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split():
        while len(word) > width:                      # từ quá dài: cắt cứng
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:width])
            word = word[width:]
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= width:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def wrap_title(text: str) -> str:
    lines = _wrap_words(text)
    if len(lines) > 2:
        lines = [lines[0], lines[1][: LINE - 1] + "…"]
    return "\n".join(lines)


def _chunks(part: str) -> list[str]:
    """Chia một phần lời đọc thành các câu phụ đề, mỗi câu tối đa 2 dòng."""
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?…])\s+", part.strip()):
        lines = _wrap_words(sentence)
        out += [" ".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]
    return [c for c in out if c]


def _ts(t: float) -> str:
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _esc(s: str) -> str:
    return s.replace("{", "(").replace("}", ")").replace("\n", r"\N")


def _ass_header() -> str:
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT_NAME},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,560,1
Style: Title,{FONT_NAME},92,&H0000F0FF,&H0000F0FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,8,60,60,380,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def build_subtitles(script: Script, durations: tuple[float, float, float], out: Path, font: Path) -> Path:
    events = []
    t0 = 0.0
    for part, dur in zip((script.hook, script.body, script.cta), durations):
        chunks = _chunks(part)
        total = sum(len(c) for c in chunks) or 1
        t = t0
        for i, c in enumerate(chunks):
            end = t0 + dur if i == len(chunks) - 1 else t + dur * len(c) / total
            events.append(f"Dialogue: 0,{_ts(t)},{_ts(end)},Sub,,0,0,0,,{_esc(chr(10).join(_wrap_words(c)))}")
            t = end
        t0 += dur
    events.insert(0, f"Dialogue: 1,{_ts(0)},{_ts(durations[0])},Title,,0,0,0,,{_esc(wrap_title(script.title_text))}")
    out.write_text(_ass_header() + "\n".join(events) + "\n", encoding="utf-8")
    return out


YELLOW, GREEN, WHITE = "&H0000F0FF&", "&H0000FF7F&", "&H00FFFFFF&"


def _norm(w: str) -> str:
    return unicodedata.normalize("NFC", w).strip(PUNCT + "\"'()").lower()


def _highlight_indices(words: list[Word], phrases: list[str]) -> set[int]:
    toks = [_norm(w.text) for w in words]
    out: set[int] = set()
    for ph in phrases:
        p = [_norm(x) for x in unicodedata.normalize("NFC", ph).split()]
        if not p:
            continue
        for i in range(len(toks) - len(p) + 1):
            if toks[i:i + len(p)] == p:
                out.update(range(i, i + len(p)))
    return out


def _groups(words: list[Word]) -> list[list[int]]:
    groups: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        text = " ".join(words[j].text for j in cur + [i])
        if cur and (len(cur) == 3 or len(text) > LINE):
            groups.append(cur)
            cur = []
        cur.append(i)
        if w.text and w.text[-1] in PUNCT:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def _timeline(parts: list[tuple[str, float, list[Word] | None]]) -> list[Word]:
    words: list[Word] = []
    offset = 0.0
    for text, dur, given in parts:
        ws = given or estimate_word_times(text, dur)
        words += [Word(text=w.text, start=offset + min(w.start, dur), end=offset + min(w.end, dur)) for w in ws]
        offset += dur
    return words


AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".aac", ".ogg"}


def pick_music(music_dir: Path, rng: random.Random) -> Path | None:
    d = Path(music_dir)
    files = sorted(p for p in d.iterdir() if p.suffix.lower() in AUDIO_EXTS) if d.is_dir() else []
    return rng.choice(files) if files else None


def find_sfx(sfx_dir: Path) -> dict[str, Path]:
    d = Path(sfx_dir)
    if not d.is_dir():
        return {}
    out: dict[str, Path] = {}
    for p in sorted(d.iterdir()):
        for key in ("whoosh", "ting"):
            if p.suffix.lower() in AUDIO_EXTS and p.stem.lower().startswith(key) and key not in out:
                out[key] = p
    return out


def build_dynamic_subtitles(script: Script, parts: list[tuple[str, float, list[Word] | None]], out: Path,
                            font: Path) -> Path:
    """Phụ đề 1-3 từ mỗi lần, từ đang đọc màu vàng, từ khóa (script.highlights) màu xanh lá và to hơn."""
    words = _timeline(parts)
    total = sum(p[1] for p in parts)
    hl = _highlight_indices(words, script.highlights)
    group_of = {i: g for g in _groups(words) for i in g}
    events = [f"Dialogue: 1,{_ts(0)},{_ts(parts[0][1])},Title,,0,0,0,,{_esc(wrap_title(script.title_text))}"]
    for i, w in enumerate(words):
        start = 0.0 if i == 0 else w.start
        end = words[i + 1].start if i + 1 < len(words) else total
        if end <= start:
            end = start + 0.01
        pieces = []
        for j in group_of[i]:
            t = _esc(words[j].text)
            if j in hl:
                pieces.append(f"{{\\c{GREEN}\\fscx115\\fscy115}}{t}{{\\c{WHITE}\\fscx100\\fscy100}}")
            elif j == i:
                pieces.append(f"{{\\c{YELLOW}}}{t}{{\\c{WHITE}}}")
            else:
                pieces.append(t)
        events.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Sub,,0,0,0,,{' '.join(pieces)}")
    out.write_text(_ass_header() + "\n".join(events) + "\n", encoding="utf-8")
    return out


def _fill(label_in: str, label_out: str) -> str:
    """Lấp khung 9:16: nền là chính ảnh phóng to + làm mờ, ảnh gốc giữ tỉ lệ ở giữa."""
    return (f"[{label_in}]split[{label_out}a][{label_out}b];"
            f"[{label_out}a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:5[{label_out}bg];"
            f"[{label_out}b]scale={W}:{H}:force_original_aspect_ratio=decrease[{label_out}fg];"
            f"[{label_out}bg][{label_out}fg]overlay=(W-w)/2:(H-h)/2,setsar=1")


def _flatten(images: list[Path], work: Path) -> list[Path]:
    """Ảnh có nền trong suốt -> dán lên nền trắng (tránh nền đen trong video)."""
    out = []
    for i, p in enumerate(images):
        with Image.open(p) as im:
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.getchannel("A"))
                dst = work / f"flat_{i}.png"
                bg.save(dst)
                out.append(dst)
                continue
        out.append(p)
    return out


def compose_video(script: Script, intro: VideoClip, body_audio: AudioClip, outro: VideoClip,
                  images: list[Path], out_path: Path, font: Path,
                  intro_audio: AudioClip | None = None, outro_audio: AudioClip | None = None,
                  music: Path | None = None, sfx: dict[str, Path] | None = None) -> VideoClip:
    """intro_audio/outro_audio: nếu có, dùng audio này (giọng TTS) thay cho tiếng trong clip avatar."""
    if not images:
        raise ValueError("Cần ít nhất 1 ảnh sản phẩm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    d_in, d_body, d_out = probe_duration(intro.path), probe_duration(body_audio.path), probe_duration(outro.path)
    ass_dir = out_path.parent / "parts"
    ass_dir.mkdir(exist_ok=True)
    parts = [(script.hook, d_in, intro_audio.words if intro_audio else None),
             (script.body, d_body, body_audio.words),
             (script.cta, d_out, outro_audio.words if outro_audio else None)]
    ass = build_dynamic_subtitles(script, parts, ass_dir / f"{out_path.stem}.ass", font)
    total = d_in + d_body + d_out
    words = _timeline(parts)
    hl = sorted(_highlight_indices(words, script.highlights))
    ting_at = words[hl[0]].start if hl else None

    images = _flatten(images, ass_dir)
    total_frames = round(d_body * FPS)
    n = len(images)
    frames = [total_frames // n] * n
    frames[-1] += total_frames - sum(frames)

    inputs = ["-i", str(intro.path), "-i", str(outro.path), "-i", str(body_audio.path)]
    for img in images:
        inputs += ["-i", str(img)]
    audio_src = {}
    for key, clip, extra in (("vin", intro, intro_audio), ("vout", outro, outro_audio)):
        if extra is not None:
            audio_src[key] = len(inputs) // 2
            inputs += ["-i", str(extra.path)]
        else:
            audio_src[key] = 0 if key == "vin" else 1

    fc = []
    for idx, lab, dur in ((0, "vin", d_in), (1, "vout", d_out)):
        fc.append(f"[{idx}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,format=yuv420p[{lab}]")
        fc.append(f"[{audio_src[lab]}:a]aresample=44100,aformat=channel_layouts=stereo,apad,atrim=0:{dur:.3f}[a{lab}]")
    for i, f in enumerate(frames):
        fc.append(_fill(f"{3 + i}:v", f"p{i}") +
                  f",zoompan=z='min(zoom+0.0008,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                  f":d={f}:s={W}x{H}:fps={FPS},format=yuv420p,trim=end_frame={f}[img{i}]")
    fc.append("".join(f"[img{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vbody]")
    fc.append("[2:a]aresample=44100,aformat=channel_layouts=stereo[abody]")
    fc.append("[vin][avin][vbody][abody][vout][avout]concat=n=3:v=1:a=1[vcat][acat]")
    ass_arg = str(ass).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
    fontsdir = str(font.parent).replace(":", r"\:").replace("'", r"\'")
    fc.append(f"[vcat]ass='{ass_arg}':fontsdir='{fontsdir}'[vfinal]")

    # Nhạc nền (tự nhỏ khi có giọng) và âm thanh nhấn nhá
    sfx = sfx or {}
    mix = ["[acat]"]
    if music is not None:
        mi = len(inputs) // 2 - inputs.count("-stream_loop")
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc.append("[acat]asplit=2[voice][key]")
        fc.append(f"[{mi}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume=0.35[mus]")
        fc.append("[mus][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[duck]")
        mix = ["[voice]", "[duck]"]
    cues = []
    if "whoosh" in sfx:
        cues += [("whoosh", d_in), ("whoosh", d_in + d_body)]
    if "ting" in sfx and ting_at is not None:
        cues.append(("ting", ting_at))
    for n, (kind, at) in enumerate(cues):
        si = len(inputs) // 2 - inputs.count("-stream_loop")
        inputs += ["-i", str(sfx[kind])]
        ms = max(0, round(at * 1000))
        fc.append(f"[{si}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.6,adelay={ms}|{ms}[sfx{n}]")
        mix.append(f"[sfx{n}]")
    if len(mix) > 1:
        fc.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first,atrim=0:{total:.3f}[afinal]")
        audio_out = "[afinal]"
    else:
        audio_out = "[acat]"

    cmd = [FFMPEG, "-v", "error", "-y", *inputs, "-filter_complex", ";".join(fc),
           "-map", "[vfinal]", "-map", audio_out, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)
    return VideoClip(path=out_path, duration_s=probe_duration(out_path))
