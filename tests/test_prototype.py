import subprocess
from pathlib import Path

import pytest
from PIL import Image

import affvid.prototype as proto
from affvid.config import Settings
from affvid.media import FFMPEG, probe_duration
from affvid.models import AudioClip, CostEntry, Script, VideoClip
from affvid.tts.base import ProviderError

SCRIPT = Script(hook="Câu mở đầu thử nghiệm.", body="Thân bài thử nghiệm ngắn gọn.", cta="Link ở bình luận.",
                hook_style="gia_soc", title_text="Thử nghiệm")


def _ff(*a):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, a)], check=True)


class FakeTTS:
    def __init__(self, name, usd):
        self.name, self.usd = name, usd

    def synthesize(self, text, out_path, ledger, run_id, item):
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
    face = tmp_path / "face.png"
    Image.new("RGB", (64, 96), (128, 128, 128)).save(face)
    fails = set()
    monkeypatch.setattr(proto, "write_script", lambda product, style, persona, client, ledger, run_id: (
        ledger.add(CostEntry(run_id=run_id, item="script", provider="anthropic", units=1, unit="tokens", usd=0.04)) or SCRIPT))
    monkeypatch.setattr(proto, "get_tts", lambda name, s: FakeTTS(name, 0.01))
    monkeypatch.setattr(proto, "get_lipsync", lambda name, s: FakeLipsync(name, 0.10, fail=name in fails))
    monkeypatch.setattr(proto, "_claude_client", lambda s: None)
    settings = Settings(_env_file=None, output_dir=tmp_path / "out", usd_to_vnd=26000)
    product_dir = Path(demo_product.images[0]).parents[1]
    return settings, product_dir, face, fails


def test_matrix_makes_one_video_per_combo_with_costs(setup):
    settings, product_dir, face, _ = setup
    report = proto.run_prototype(product_dir, ["fpt", "elevenlabs"], ["fal", "heygen"], "gia_soc", settings, face=face)
    run_dir = report.parent
    assert sorted(p.name for p in run_dir.glob("*.mp4")) == [
        "elevenlabs__fal.mp4", "elevenlabs__heygen.mp4", "fpt__fal.mp4", "fpt__heygen.mp4"]
    text = report.read_text("utf-8")
    # 1 video thật: kịch bản (0.04) + 3 đoạn giọng (0.03) + 2 đoạn avatar (0.20) = 0.27 USD = 7.020 đ
    assert text.count("7.020 đ") == 4
    assert "Câu mở đầu thử nghiệm." in text
    assert "142 video" in text  # 1.000.000 // 7.020


def test_one_provider_failing_does_not_stop_others(setup):
    settings, product_dir, face, fails = setup
    fails.add("heygen")
    report = proto.run_prototype(product_dir, ["fpt", "elevenlabs"], ["fal", "heygen"], "gia_soc", settings, face=face)
    assert len(list(report.parent.glob("*.mp4"))) == 2
    assert report.read_text("utf-8").count("heygen: hết hạn mức") == 2


def test_all_fail_writes_report_and_cli_exits_1(setup, monkeypatch):
    settings, product_dir, face, fails = setup
    fails.update({"fal"})
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    code = proto.main([str(product_dir), "--tts", "fpt", "--lipsync", "fal", "--face", str(face)])
    assert code == 1
    [report] = list((settings.output_dir).glob("*/report.md"))
    assert "fal: hết hạn mức" in report.read_text("utf-8")


def test_missing_face_raises_clear_error(setup):
    settings, product_dir, _, _ = setup
    with pytest.raises(FileNotFoundError, match="gương mặt"):
        proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings, face=Path("/nope.png"))


def test_failed_combos_still_show_spend_and_run_total(setup):
    settings, product_dir, face, fails = setup
    fails.add("heygen")
    text = proto.run_prototype(product_dir, ["fpt", "elevenlabs"], ["fal", "heygen"], "gia_soc", settings, face=face).read_text("utf-8")
    # kịch bản 0.04 + giọng 2×0.03 + fal 2×0.20 = 0.50 USD
    assert "Tổng chi phí lần chạy: 13.000 đ" in text
    heygen_rows = [l for l in text.splitlines() if "__heygen" in l]
    assert all("1.820 đ" in l for l in heygen_rows)  # kịch bản + giọng đã trả dù tổ hợp lỗi


def test_script_failure_still_writes_report(setup, monkeypatch):
    settings, product_dir, face, _ = setup
    def boom(*a):
        raise proto.ScriptError("Claude không trả kịch bản")
    monkeypatch.setattr(proto, "write_script", boom)
    report = proto.run_prototype(product_dir, ["fpt"], ["fal"], "gia_soc", settings, face=face)
    assert "Claude không trả kịch bản" in report.read_text("utf-8")
    assert not list(report.parent.glob("*.mp4"))
