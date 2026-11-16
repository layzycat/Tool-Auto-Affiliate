"""Chạy bản thử: 1 sản phẩm -> 1 video cho mỗi tổ hợp (giọng × avatar) + báo cáo chi phí.

Ví dụ:
  uv run python -m affvid.prototype samples/product-demo --kol linh minh --tts fpt --lipsync fal
"""
from __future__ import annotations

import argparse
import sys
import traceback
from datetime import datetime
from pathlib import Path

from affvid.compose import compose_video
from affvid.config import Settings, load_settings
from affvid.costs import CostLedger
from affvid.lipsync import get_lipsync
from affvid.models import Product
from affvid import persona as persona_mod
from affvid.kol_picker import pick_kol
from affvid.persona import load_all, load_persona
from affvid.script_writer import HOOK_STYLES, ScriptError, write_script
from affvid.tts import get_tts

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "assets" / "fonts" / "BeVietnamPro-Bold.ttf"
PASS_VND = 16_600            # đủ 2 video/ngày trong 1.000.000 đ/tháng
IDEAL_VND = (8_000, 11_000)  # mức lý tưởng cho 3-5 video/ngày


def _claude_client(settings: Settings):
    import anthropic
    return anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else anthropic.Anthropic()


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


def run_prototype(product_dir: Path, tts_names: list[str], lipsync_names: list[str], hook_style: str,
                  settings: Settings, kols: list[str] | None = None) -> Path:
    """kols=None: tự chọn 1 KOL hợp sản phẩm; ngược lại chạy lần lượt từng KOL."""
    product = Product.from_dir(Path(product_dir))
    candidates = [load_persona(k, persona_mod.KOL_DIR) for k in kols] if kols else load_all(persona_mod.KOL_DIR)
    for p in candidates:          # kiểm tra trước mọi lệnh gọi dịch vụ trả phí
        p.require_face()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(settings.output_dir) / run_id
    parts = run_dir / "parts"  # file trung gian (giọng, đoạn avatar, phụ đề)
    parts.mkdir(parents=True, exist_ok=True)
    ledger = CostLedger(run_dir / "costs.jsonl")
    rate = settings.usd_to_vnd
    client = _claude_client(settings)
    rows: list[dict] = []
    scripts = {}
    errors: list[str] = []
    try:
        personas = candidates if kols else [pick_kol(product, candidates, client, ledger, run_id, {})]
    except Exception as e:  # noqa: BLE001 - vẫn ghi báo cáo
        personas = []
        errors.append(f"Lỗi khi tự chọn KOL: {e}")
    for persona in personas:
        k = persona.id
        try:
            script = write_script(product, hook_style, persona, client, ledger, run_id)
            scripts[k] = script
        except Exception as e:  # noqa: BLE001 - ghi lỗi, chạy tiếp KOL khác
            errors.append(f"Lỗi viết kịch bản cho {persona.name}: {e}")
            continue
        for t_name in tts_names:
            audio, tts_err = {}, None
            try:
                tts = get_tts(t_name, settings)
                for part in ("hook", "body", "cta"):
                    audio[part] = tts.synthesize(getattr(script, part), parts / f"{k}_{t_name}_{part}.mp3",
                                                 ledger, run_id, f"tts:{k}:{t_name}",
                                                 voice=persona.voices.get(t_name) or None)
            except Exception as e:  # noqa: BLE001 - ghi lỗi vào báo cáo, chạy tiếp tổ hợp khác
                tts_err = str(e)
            for l_name in lipsync_names:
                combo = f"{k}__{t_name}__{l_name}"
                row = {"kol": persona.name, "combo": combo, "video": None, "duration": None, "error": tts_err}
                if tts_err is None:
                    try:
                        lip = get_lipsync(l_name, settings)
                        face = persona.face
                        intro = lip.animate(face, audio["hook"].path, parts / f"{combo}_intro.mp4", ledger, run_id, f"lip:{combo}")
                        outro = lip.animate(face, audio["cta"].path, parts / f"{combo}_outro.mp4", ledger, run_id, f"lip:{combo}")
                        v = compose_video(script, intro, audio["body"], outro, product.images, run_dir / f"{combo}.mp4",
                                          FONT, intro_audio=audio["hook"], outro_audio=audio["cta"])
                        row.update(video=v.path.name, duration=v.duration_s)
                    except Exception as e:  # noqa: BLE001
                        row["error"] = str(e) or traceback.format_exc(limit=1)
                # chi phí 1 video thật = trọn kịch bản + trọn giọng đọc + avatar (+ chọn KOL nếu có)
                row["cost"] = (ledger.total_vnd(run_id, "kol_pick", usd_to_vnd=rate)
                               + ledger.total_vnd(run_id, f"script:{k}", usd_to_vnd=rate)
                               + ledger.total_vnd(run_id, f"tts:{k}:{t_name}", usd_to_vnd=rate)
                               + ledger.total_vnd(run_id, f"lip:{combo}", usd_to_vnd=rate))
                rows.append(row)

    report = run_dir / "report.md"
    report.write_text(_report(product, scripts, rows, settings, ledger, run_id, errors), encoding="utf-8")
    return report


def _report(product, scripts, rows, settings, ledger, run_id, errors) -> str:
    total = ledger.total_vnd(run_id, usd_to_vnd=settings.usd_to_vnd)
    lines = [f"# Báo cáo bản thử: {product.name}", "",
             "> Giá dịch vụ trong code là ước tính, cần đối chiếu hóa đơn thật trước khi chọn.", "",
             f"**Tổng chi phí lần chạy: {_vnd(total)}**", ""]
    lines += [f"**{e}**" for e in errors] + ([""] if errors else [])
    if rows:
        lines += ["| KOL | Tổ hợp | Video | Thời lượng | Chi phí 1 video | Đạt ≤16.600 đ? | Trong 8.000–11.000 đ? | Video/tháng với 1 triệu | Lỗi |",
                  "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ok = r["video"] is not None
        per_month = f"{settings.monthly_budget_vnd // r['cost']} video" if ok and r["cost"] else "-"
        lines.append("| {k} | {c} | {v} | {d} | {cost} | {p} | {i} | {m} | {e} |".format(
            k=r["kol"], c=r["combo"], v=r["video"] or "-", d=f"{r['duration']:.1f}s" if ok else "-",
            cost=_vnd(r["cost"]) + ("" if ok else " (đã tốn, không ra video)"),
            p=("Có" if r["cost"] <= PASS_VND else "Không") if ok else "-",
            i=("Có" if r["cost"] <= IDEAL_VND[1] else "Không") if ok else "-",
            m=per_month, e=(r["error"] or "").replace("|", "/").replace("\n", " ")))
    for k, script in scripts.items():
        lines += ["", f"## Kịch bản của {k} ({script.hook_style})", "", f"**Tiêu đề:** {script.title_text}", "",
                  f"**Mở đầu:** {script.hook}", "", f"**Thân bài:** {script.body}", "", f"**Kêu gọi:** {script.cta}", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="affvid.prototype", description="Chạy bản thử video avatar")
    ap.add_argument("product_dir", type=Path)
    ap.add_argument("--tts", nargs="+", default=["fpt", "elevenlabs"])
    ap.add_argument("--lipsync", nargs="+", default=["fal", "heygen"])
    ap.add_argument("--hook", default="gia_soc", choices=list(HOOK_STYLES))
    ap.add_argument("--kol", nargs="+", default=None, help="id KOL (linh minh). Bỏ trống = tự chọn theo sản phẩm")
    a = ap.parse_args(argv)
    try:
        report = run_prototype(a.product_dir, a.tts, a.lipsync, a.hook, load_settings(), kols=a.kol)
    except (FileNotFoundError, ValueError) as e:  # thiếu ảnh mặt, KOL không tồn tại, sản phẩm thiếu ảnh...
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    print(f"Báo cáo: {report}")
    return 0 if any(report.parent.glob("*.mp4")) else 1


if __name__ == "__main__":
    sys.exit(main())
