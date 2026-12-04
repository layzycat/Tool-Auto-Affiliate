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
    def __init__(self, name, usd, voices_seen, calls=None):
        self.name, self.usd, self.voices_seen, self.calls = name, usd, voices_seen, calls if calls is not None else []

    def synthesize(self, text, out_path, ledger, run_id, item, voice=None):
        self.voices_seen.append(voice)
        self.calls.append(text)
        _ff("-f", "lavfi", "-i", "sine=d=2", out_path)
        ledger.add(CostEntry(run_id=run_id, item=item, provider=self.name, units=len(text), unit="chars", usd=self.usd))
        return AudioClip(path=out_path, duration_s=probe_duration(out_path))


class FakeLipsync:
    def __init__(self, name, usd, fail=False, faces=None):
        self.name, self.usd, self.fail, self.faces = name, usd, fail, faces if faces is not None else []

    def animate(self, face, audio, out_path, ledger, run_id, item):
        self.faces.append((Path(face).name, Path(out_path).name))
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
    state = {"fails": set(), "voices": [], "picked": [], "tts_calls": [], "faces": [], "holding": "ok"}

    def fake_set(product, persona, client, ledger, run_id, styles=None):
        ledger.add(CostEntry(run_id=run_id, item=f"script:{persona.id}", provider="anthropic", units=1, unit="tokens", usd=0.04))
        return [_script(persona.id).model_copy(update={"hook_style": st, "hook": f"Mở đầu {st}."})
                for st in (styles or ["gia_soc", "van_de_giai_phap", "so_sanh"])]
    monkeypatch.setattr(proto, "write_script_set", fake_set)

    def fake_holding(persona, product, settings, cache_dir, ledger, run_id):
        if state["holding"] != "ok":
            return None
        p = Path(cache_dir) / f"{persona.id}_hold.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (64, 96), (1, 2, 3)).save(p)
        ledger.add(CostEntry(run_id=run_id, item=f"holding:{persona.id}", provider="fal", units=1, unit="image", usd=0.02))
        return p
    monkeypatch.setattr(proto, "make_holding_image", fake_holding)
    monkeypatch.setattr(proto, "get_tts", lambda name, s: FakeTTS(name, 0.01, state["voices"], state["tts_calls"]))
    monkeypatch.setattr(proto, "get_lipsync", lambda name, s: FakeLipsync(name, 0.10, fail=name in state["fails"], faces=state["faces"]))
    monkeypatch.setattr(proto, "_claude_client", lambda s: None)

    def fake_pick(product, personas, client, ledger, run_id, recent_counts):
        state["picked"].append([p.id for p in personas])
        return next(p for p in personas if p.id == "minh")
    monkeypatch.setattr(proto, "pick_kol", fake_pick)
    settings = Settings(_env_file=None, output_dir=tmp_path / "out", usd_to_vnd=26000, db_path=tmp_path / "db.sqlite")
    product_dir = Path(demo_product.images[0]).parents[1]
    return settings, product_dir, kol_dir, state


def _run(settings, product_dir, **kw):
    kw.setdefault("styles", ["gia_soc"])
    return proto.run_prototype(product_dir, kw.pop("tts", ["fpt"]), kw.pop("lip", ["fal"]), settings,
                               music_dir=Path("/nonexistent"), sfx_dir=Path("/nonexistent"), **kw)


def test_three_variants_share_body_and_outro(setup):
    settings, product_dir, _, state = setup
    report = _run(settings, product_dir, kols=["linh"], styles=None)
    names = sorted(p.name for p in report.parent.glob("*.mp4"))
    assert names == ["linh__fpt__fal__gia_soc.mp4", "linh__fpt__fal__so_sanh.mp4", "linh__fpt__fal__van_de_giai_phap.mp4"]
    assert len(state["tts_calls"]) == 5          # thân bài, kết, 3 câu mở đầu
    assert len(state["faces"]) == 4              # 1 avatar kết + 3 avatar mở đầu


def test_holding_image_used_only_for_intro(setup):
    settings, product_dir, _, state = setup
    _run(settings, product_dir, kols=["linh"], styles=None)
    outro = [f for f, out in state["faces"] if "outro" in out]
    intro = [f for f, out in state["faces"] if "intro" in out]
    assert outro == ["linh_face.png"] and set(intro) == {"linh_hold.png"}


def test_holding_failure_falls_back_to_face(setup):
    settings, product_dir, _, state = setup
    state["holding"] = "fail"
    report = _run(settings, product_dir, kols=["linh"])
    assert {f for f, _ in state["faces"]} == {"linh_face.png"}
    assert "| không |" in report.read_text("utf-8")
    assert len(list(report.parent.glob("*.mp4"))) == 1


def test_no_holding_flag(setup):
    settings, product_dir, _, state = setup
    _run(settings, product_dir, kols=["linh"], holding=False)
    assert {f for f, _ in state["faces"]} == {"linh_face.png"}


def test_variant_cost_vs_full_cost(setup):
    settings, product_dir, _, _ = setup
    text = _run(settings, product_dir, kols=["linh"], styles=None).read_text("utf-8")
    # chung: kịch bản 0.04 + ảnh cầm 0.02 + giọng thân+kết 0.02 + avatar kết 0.10 = 0.18 USD = 4.680 đ
    # thêm mỗi biến thể: giọng mở đầu 0.01 + avatar mở đầu 0.10 = 0.11 USD = 2.860 đ ; đầy đủ = 7.540 đ
    assert "4.680 đ" in text
    assert text.count("2.860 đ") == 3 and text.count("7.540 đ") == 3
    assert "132 video" in text   # 1.000.000 // 7.540


def test_voice_comes_from_persona(setup):
    settings, product_dir, _, state = setup
    _run(settings, product_dir, kols=["linh", "minh"])
    assert state["voices"] == ["banmai"] * 3 + ["leminh"] * 3


def test_two_kols_three_styles_no_overwrite(setup):
    settings, product_dir, _, _ = setup
    report = _run(settings, product_dir, kols=["linh", "minh"], styles=None)
    assert len({p.name for p in report.parent.glob("*.mp4")}) == 6


def test_missing_face_fails_before_any_paid_call(setup):
    settings, product_dir, kol_dir, _ = setup
    (kol_dir / "minh_face.png").unlink()
    with pytest.raises(FileNotFoundError, match="Minh"):
        _run(settings, product_dir, kols=["linh", "minh"])
    assert not list(Path(settings.output_dir).glob("*/costs.jsonl"))


def test_auto_pick_uses_picker_result(setup):
    settings, product_dir, _, state = setup
    report = _run(settings, product_dir)
    assert state["picked"] == [["linh", "minh"]]
    assert [p.name for p in report.parent.glob("*.mp4")] == ["minh__fpt__fal__gia_soc.mp4"]


def test_one_provider_failing_does_not_stop_others(setup):
    settings, product_dir, _, state = setup
    state["fails"].add("heygen")
    report = _run(settings, product_dir, kols=["linh"], tts=["fpt", "elevenlabs"], lip=["fal", "heygen"])
    assert len(list(report.parent.glob("*.mp4"))) == 2
    assert report.read_text("utf-8").count("heygen: hết hạn mức") == 2


def test_script_failure_for_one_kol_still_runs_other(setup, monkeypatch):
    settings, product_dir, _, _ = setup
    orig = proto.write_script_set

    def maybe_fail(product, persona, *a, **kw):
        if persona.id == "linh":
            raise proto.ScriptError("Claude không trả kịch bản")
        return orig(product, persona, *a, **kw)
    monkeypatch.setattr(proto, "write_script_set", maybe_fail)
    report = _run(settings, product_dir, kols=["linh", "minh"])
    assert "Claude không trả kịch bản" in report.read_text("utf-8")
    assert [p.name for p in report.parent.glob("*.mp4")] == ["minh__fpt__fal__gia_soc.mp4"]


def test_auto_pick_failure_still_writes_report(setup, monkeypatch):
    settings, product_dir, _, _ = setup
    def boom(*a):
        raise RuntimeError("API lỗi khi chọn KOL")
    monkeypatch.setattr(proto, "pick_kol", boom)
    assert "API lỗi khi chọn KOL" in _run(settings, product_dir).read_text("utf-8")


def test_all_fail_cli_exits_1(setup, monkeypatch):
    settings, product_dir, _, state = setup
    state["fails"].add("fal")
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    assert proto.main([str(product_dir), "--tts", "fpt", "--lipsync", "fal", "--kol", "linh", "--styles", "gia_soc"]) == 1


def test_cli_missing_face_prints_message_no_traceback(setup, monkeypatch, capsys):
    settings, product_dir, kol_dir, _ = setup
    (kol_dir / "linh_face.png").unlink()
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    assert proto.main([str(product_dir), "--kol", "linh"]) == 2
    out = capsys.readouterr()
    assert "Chưa có ảnh gương mặt của Linh" in out.out + out.err


def test_run_registers_videos_and_costs_in_store(setup, tmp_path):
    from affvid.store import Store
    settings, product_dir, _, _ = setup
    store = Store(tmp_path / "s.db")
    _run(settings, product_dir, kols=["linh"], styles=None, store=store)
    vids = store.list("pending")
    assert len(vids) == 3 and {v.style for v in vids} == {"gia_soc", "van_de_giai_phap", "so_sanh"}
    assert all(v.path.exists() and v.cost_vnd == 7540 and v.affiliate_url for v in vids)
    from datetime import date
    assert store.month_cost_vnd(date.today().strftime("%Y-%m")) > 0


def test_cli_stops_when_monthly_budget_reached(setup, monkeypatch, capsys):
    from datetime import datetime as _dt

    from affvid.store import Store
    settings, product_dir, _, state = setup
    Store(settings.db_path).add_cost("old", "x", settings.monthly_budget_vnd, at=_dt.now().isoformat())
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    assert proto.main([str(product_dir), "--kol", "linh"]) == 3
    assert "trần" in capsys.readouterr().err and state["tts_calls"] == []


def test_stops_mid_run_when_cap_reached(setup, tmp_path):
    from datetime import datetime as _dt

    from affvid.store import Store
    settings, product_dir, _, state = setup
    store = Store(tmp_path / "cap.db")
    store.add_cost("old", "x", settings.monthly_budget_vnd - 500, at=_dt.now().isoformat())
    report = _run(settings, product_dir, kols=["linh"], store=store)   # kịch bản tốn ~1.040 đ → vượt trần
    assert state["tts_calls"] == [] and "trần" in report.read_text("utf-8")
    assert store.month_cost_vnd(_dt.now().strftime("%Y-%m")) >= settings.monthly_budget_vnd


def test_costs_reach_store_even_if_run_crashes(setup, tmp_path, monkeypatch):
    from datetime import datetime as _dt

    from affvid.store import Store
    settings, product_dir, _, _ = setup
    store = Store(tmp_path / "c.db")
    def crash(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(proto, "make_holding_image", crash)
    with pytest.raises(KeyboardInterrupt):
        _run(settings, product_dir, kols=["linh"], store=store)
    assert store.month_cost_vnd(_dt.now().strftime("%Y-%m")) > 0   # tiền kịch bản đã ghi


def test_lipsync_fails_on_holding_image_retries_with_face(setup, monkeypatch):
    settings, product_dir, _, state = setup
    orig = FakeLipsync.animate

    def picky(self, face, audio, out_path, ledger, run_id, item):
        if "hold" in Path(face).name:
            raise ProviderError("fal: không nhận ảnh")
        return orig(self, face, audio, out_path, ledger, run_id, item)
    monkeypatch.setattr(FakeLipsync, "animate", picky)
    report = _run(settings, product_dir, kols=["linh"])
    assert len(list(report.parent.glob("*.mp4"))) == 1 and "| không |" in report.read_text("utf-8")


def test_cli_defaults_are_the_free_cheap_config(setup, monkeypatch):
    settings, product_dir, _, _ = setup
    seen = {}
    monkeypatch.setattr(proto, "load_settings", lambda: settings)
    monkeypatch.setattr(proto, "run_prototype", lambda d, tts, lip, s, **kw: seen.update(tts=tts, lip=lip, **kw)
                        or (product_dir / "report.md"))
    proto.main([str(product_dir), "--kol", "linh"])
    assert seen["tts"] == ["korva"] and seen["lip"] == ["still"]
    assert seen["styles"] == ["van_de_giai_phap"] and seen["holding"] is False


def test_free_only_refuses_claude():
    from affvid.config import Settings
    with pytest.raises(ValueError, match="FREE_ONLY"):
        proto._claude_client(Settings(_env_file=None, free_only=True, llm_provider="claude"))
