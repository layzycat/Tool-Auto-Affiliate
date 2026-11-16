import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

import affvid.persona as persona_mod
import affvid.prototype as proto
from affvid.config import Settings
from affvid.media import FFMPEG, probe_duration
from affvid.models import AudioClip, CostEntry, Script, VideoClip
from affvid.tts.base import ProviderError


def _script(kol):
    return Script(hook="Câu mở đầu thử nghiệm.", body="Thân bài thử nghiệm ngắn gọn.", cta="Link ở bình luận.",
                  hook_style="gia_soc", title_text="Thử nghiệm", kol=kol)


def _ff(*a):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, a)], check=True)


class FakeTTS:
    def __init__(self, name, usd, voices_seen):
        self.name, self.usd, self.voices_seen = name, usd, voices_seen

    def synthesize(self, text, out_path, ledger, run_id, item, voice=None):
        self.voices_seen.append(voice)
        _ff("-f", "lavfi", "-i", "sine=d=2", out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=len(text), unit="chars", usd=self.usd))
        return AudioClip(path=out_path, duration_s=probe_duration(out_path))


class FakeLipsync:
    def __init__(self, name, usd, fail=False):
        self.name, self.usd, self.fail = name, usd, fail

    def animate(self, face, audio, out_path, ledger, run_id, item):
        if self.fail:
            raise ProviderError(f"{self.name}: hết hạn mức")
        _ff("-f", "lavfi", "-i", "color=gray:s=96x160:d=2", "-i", audio, "-shortest", "-pix_fmt", "yuv420p", out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=2, unit="s", usd=self.usd))
        return VideoClip(path=out_path, duration_s=probe_duration(out_path))


@pytest.fixture
def setup(tmp_path, monkeypatch, demo_product):
    kol_dir = tmp_path / "kols"
    kol_dir.mkdir()
    for k in ("linh", "minh"):
        shutil.copy(persona_mod.KOL_DIR / f"{k}.toml", kol_dir)
        Image.new("RGB", (64, 96), (128, 128, 128)).save(kol_dir / f"{k}_face.png")
    monkeypatch.setattr(persona_mod, "KOL_DIR", kol_dir)
    state = {"fails": set(), "voices": [], "picked": []}
    monkeypatch.setattr(proto, "write_script", lambda product, style, persona, client, ledger, run_id: (
        ledger.add(CostEntry(run_id=run_id, item=f"script:{persona.id}", provider="anthropic", units=1, unit="tokens",
                             usd=0.04)) or _script(persona.id)))
    monkeypatch.setattr(proto, "get_tts", lambda name, s: FakeTTS(name, 0.01, state["voices"]))
    monkeypatch.setattr(proto, "get_lipsync", lambda name, s: FakeLipsync(name, 0.10, fail=name in state["fails"]))
    monkeypatch.setattr(proto, "_claude_client", lambda s: None)

    def fake_pick(product, personas, client, ledger, run_id, recent_counts):
        state["picked"].append([p.id for p in personas])
        return next(p for p in personas if p.id == "minh")
    monkeypatch.setattr(proto, "pick_kol", fake_pick)
    settings = Settings(_env_file=None, output_dir=tmp_path / "out", usd_to_vnd=26000)
    product_dir = Path(demo_product.images[0]).parents[1]
    return settings, product_dir, kol_dir, state


def test_matrix_per_kol_one_video_per_combo_with_costs(setup):
    settings, product_dir, _, state = setup
    report = proto.run_prototype(product_dir, ["fpt", "elevenlabs"], ["fal", "heygen"], "gia_soc", settings,
                                 kols=["linh", "minh"])
    names = sorted(p.name for p in report.parent.glob("*.mp4"))
    assert len(names) == 8 and names[0] == "linh__elevenlabs__fal.mp4" and names[-1] == "minh__fpt__heygen.mp4"
    text = report.read_text("utf-8")
    # 1 video thật: kịch bản (0.04) + 3 đoạn giọng (0.03) + 2 đoạn avatar (0.20) = 0.27 USD = 7.020 đ
    assert text.count("7.020 đ") == 8
    assert "| Linh |" in text and "| Minh |" in text
    assert "142 video" in text


def test_voice_comes_from_persona(setup):
    settings, product_dir, _, state = setup
    proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings, kols=["linh", "minh"])
    assert state["voices"] == ["banmai"] * 3 + ["leminh"] * 3


def test_missing_face_fails_before_any_paid_call(setup):
    settings, product_dir, kol_dir, _ = setup
    (kol_dir / "minh_face.png").unlink()
    with pytest.raises(FileNotFoundError, match="Minh"):
        proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings, kols=["linh", "minh"])
    assert not list(Path(settings.output_dir).glob("*/costs.jsonl"))


def test_auto_pick_uses_picker_result(setup):
    settings, product_dir, _, state = setup
    report = proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings)
    assert state["picked"] == [["linh", "minh"]]
    assert [p.name for p in report.parent.glob("*.mp4")] == ["minh__fpt__fal.mp4"]


def test_one_provider_failing_does_not_stop_others(setup):
    settings, product_dir, _, state = setup
    state["fails"].add("heygen")
    report = proto.run_prototype(product_dir, ["fpt", "elevenlabs"], ["fal", "heygen"], "gia_soc", settings, kols=["linh"])
    assert len(list(report.parent.glob("*.mp4"))) == 2
    text = report.read_text("utf-8")
    assert text.count("heygen: hết hạn mức") == 2
    # kịch bản 0.04 + giọng 2×0.03 + fal 2×0.20 = 0.50 USD
    assert "Tổng chi phí lần chạy: 13.000 đ" in text
    assert all("1.820 đ" in l for l in text.splitlines() if "__heygen" in l)


def test_script_failure_for_one_kol_still_runs_other(setup, monkeypatch):
    settings, product_dir, _, _ = setup
    orig = proto.write_script

    def maybe_fail(product, style, persona, *a):
        if persona.id == "linh":
            raise proto.ScriptError("Claude không trả kịch bản")
        return orig(product, style, persona, *a)
    monkeypatch.setattr(proto, "write_script", maybe_fail)
    report = proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings, kols=["linh", "minh"])
    assert "Claude không trả kịch bản" in report.read_text("utf-8")
    assert [p.name for p in report.parent.glob("*.mp4")] == ["minh__fpt__fal.mp4"]


def test_all_fail_cli_exits_1(setup, monkeypatch):
    settings, product_dir, _, state = setup
    state["fails"].add("fal")
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    assert proto.main([str(product_dir), "--tts", "fpt", "--lipsync", "fal", "--kol", "linh"]) == 1
    [report] = list(Path(settings.output_dir).glob("*/report.md"))
    assert "fal: hết hạn mức" in report.read_text("utf-8")


def test_auto_pick_failure_still_writes_report(setup, monkeypatch):
    settings, product_dir, _, _ = setup
    def boom(*a):
        raise RuntimeError("API lỗi khi chọn KOL")
    monkeypatch.setattr(proto, "pick_kol", boom)
    report = proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings)
    assert "API lỗi khi chọn KOL" in report.read_text("utf-8")


def test_cli_missing_face_prints_message_no_traceback(setup, monkeypatch, capsys):
    settings, product_dir, kol_dir, _ = setup
    (kol_dir / "linh_face.png").unlink()
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    assert proto.main([str(product_dir), "--kol", "linh"]) == 2
    out = capsys.readouterr()
    assert "Chưa có ảnh gương mặt của Linh" in out.out + out.err and "Traceback" not in out.err
