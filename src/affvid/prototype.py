"""Chạy bản thử: 1 sản phẩm -> 1 video cho mỗi tổ hợp (giọng × avatar) + báo cáo chi phí.

Ví dụ:
  uv run python -m affvid.prototype samples/product-demo --tts fpt elevenlabs --lipsync fal heygen --hook gia_soc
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
from affvid.persona import load_all
from affvid.script_writer import HOOK_STYLES, ScriptError, write_script
from affvid.tts import get_tts

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FACE = ROOT / "assets" / "avatar_face.png"
FONT = ROOT / "assets" / "fonts" / "BeVietnamPro-Bold.ttf"
PASS_VND = 16_600            # đủ 2 video/ngày trong 1.000.000 đ/tháng
IDEAL_VND = (8_000, 11_000)  # mức lý tưởng cho 3-5 video/ngày


def _claude_client(settings: Settings):
    import anthropic
    return anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else anthropic.Anthropic()


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


def run_prototype(product_dir: Path, tts_names: list[str], lipsync_names: list[str], hook_style: str,
                  settings: Settings, face: Path = DEFAULT_FACE) -> Path:
    face = Path(face)
    if not face.exists():
        raise FileNotFoundError(f"Chưa có ảnh gương mặt kênh: {face}. Tạo ảnh rồi chạy lại (xem Task 4 bước 1).")
    product = Product.from_dir(Path(product_dir))
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(settings.output_dir) / run_id
    parts = run_dir / "parts"  # file trung gian (giọng, đoạn avatar, phụ đề)
    parts.mkdir(parents=True, exist_ok=True)
    ledger = CostLedger(run_dir / "costs.jsonl")
    rate = settings.usd_to_vnd

    rows: list[dict] = []
    try:
        script = write_script(product, hook_style, load_all()[0], _claude_client(settings), ledger, run_id)
    except Exception as e:  # noqa: BLE001 - vẫn ghi báo cáo để thấy lỗi và tiền đã tốn
        report = run_dir / "report.md"
        report.write_text(_report(product, None, [], settings, ledger, run_id, f"Lỗi viết kịch bản: {e}"),
                          encoding="utf-8")
        return report

    for t_name in tts_names:
        audio, tts_err = {}, None
        try:
            tts = get_tts(t_name, settings)
            for part in ("hook", "body", "cta"):
                audio[part] = tts.synthesize(getattr(script, part), parts / f"{t_name}_{part}.mp3",
                                             ledger, run_id, f"tts:{t_name}")
        except Exception as e:  # noqa: BLE001 - ghi lỗi vào báo cáo, chạy tiếp tổ hợp khác
            tts_err = str(e)
        for l_name in lipsync_names:
            combo = f"{t_name}__{l_name}"
            row = {"combo": combo, "video": None, "duration": None, "error": tts_err}
            if tts_err is None:
                try:
                    lip = get_lipsync(l_name, settings)
                    intro = lip.animate(face, audio["hook"].path, parts / f"{combo}_intro.mp4", ledger, run_id, f"lip:{combo}")
                    outro = lip.animate(face, audio["cta"].path, parts / f"{combo}_outro.mp4", ledger, run_id, f"lip:{combo}")
                    v = compose_video(script, intro, audio["body"], outro, product.images, run_dir / f"{combo}.mp4", FONT,
                                      intro_audio=audio["hook"], outro_audio=audio["cta"])
                    row.update(video=v.path.name, duration=v.duration_s)
                except Exception as e:  # noqa: BLE001
                    row["error"] = str(e) or traceback.format_exc(limit=1)
            # chi phí 1 video thật nếu chọn tổ hợp này = trọn kịch bản + trọn giọng đọc + avatar
            row["cost"] = (ledger.total_vnd(run_id, "script", usd_to_vnd=rate)
                           + ledger.total_vnd(run_id, f"tts:{t_name}", usd_to_vnd=rate)
                           + ledger.total_vnd(run_id, f"lip:{combo}", usd_to_vnd=rate))
            rows.append(row)

    report = run_dir / "report.md"
    report.write_text(_report(product, script, rows, settings, ledger, run_id), encoding="utf-8")
    return report


def _report(product, script, rows, settings, ledger, run_id, error: str | None = None) -> str:
    total = ledger.total_vnd(run_id, usd_to_vnd=settings.usd_to_vnd)
    lines = [f"# Báo cáo bản thử: {product.name}", "",
             "> Giá dịch vụ trong code là ước tính, cần đối chiếu hóa đơn thật trước khi chọn.", "",
             f"**Tổng chi phí lần chạy: {_vnd(total)}**", ""]
    if error:
        lines += [f"**{error}**", ""]
    if rows:
        lines += ["| Tổ hợp | Video | Thời lượng | Chi phí 1 video | Đạt ≤16.600 đ? | Trong 8.000–11.000 đ? | Video/tháng với 1 triệu | Lỗi |",
                  "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ok = r["video"] is not None
        per_month = f"{settings.monthly_budget_vnd // r['cost']} video" if ok and r["cost"] else "-"
        lines.append("| {c} | {v} | {d} | {cost} | {p} | {i} | {m} | {e} |".format(
            c=r["combo"], v=r["video"] or "-", d=f"{r['duration']:.1f}s" if ok else "-",
            cost=_vnd(r["cost"]) + ("" if ok else " (đã tốn, không ra video)"),
            p=("Có" if r["cost"] <= PASS_VND else "Không") if ok else "-",
            i=("Có" if r["cost"] <= IDEAL_VND[1] else "Không") if ok else "-",
            m=per_month, e=(r["error"] or "").replace("|", "/").replace("\n", " ")))
    if script:
        lines += ["", f"## Kịch bản ({script.hook_style})", "", f"**Tiêu đề:** {script.title_text}", "",
                  f"**Mở đầu:** {script.hook}", "", f"**Thân bài:** {script.body}", "", f"**Kêu gọi:** {script.cta}", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="affvid.prototype", description="Chạy bản thử video avatar")
    ap.add_argument("product_dir", type=Path)
    ap.add_argument("--tts", nargs="+", default=["fpt", "elevenlabs"])
    ap.add_argument("--lipsync", nargs="+", default=["fal", "heygen"])
    ap.add_argument("--hook", default="gia_soc", choices=list(HOOK_STYLES))
    ap.add_argument("--face", type=Path, default=DEFAULT_FACE)
    a = ap.parse_args(argv)
    report = run_prototype(a.product_dir, a.tts, a.lipsync, a.hook, load_settings(), face=a.face)
    print(f"Báo cáo: {report}")
    return 0 if any(report.parent.glob("*.mp4")) else 1


if __name__ == "__main__":
    sys.exit(main())
