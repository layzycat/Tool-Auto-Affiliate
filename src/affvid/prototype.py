"""Chạy bản thử: 1 sản phẩm -> 1 video cho mỗi tổ hợp (giọng × avatar) + báo cáo chi phí.

Ví dụ:
  uv run python -m affvid.prototype samples/product-demo --kol linh --tts fpt --lipsync fal
"""
from __future__ import annotations

import argparse
import random
import sys
import traceback
from datetime import datetime
from pathlib import Path

from affvid.compose import compose_video, find_sfx, pick_music
from affvid.config import Settings, load_settings
from affvid.costs import CostLedger
from affvid.lipsync import get_lipsync
from affvid.models import Product
from affvid import persona as persona_mod
from affvid.kol_picker import pick_kol
from affvid.persona import load_all, load_persona
from affvid.store import Store
from affvid.holding import make_holding_image
from affvid.script_writer import HOOK_STYLES, ScriptError, write_script_set
from affvid.tts import get_tts

ROOT = Path(__file__).resolve().parents[2]
FONT = ROOT / "assets" / "fonts" / "BeVietnamPro-Bold.ttf"
MUSIC_DIR = ROOT / "assets" / "music"
SFX_DIR = ROOT / "assets" / "sfx"
PASS_VND = 16_600            # đủ 2 video/ngày trong 1.000.000 đ/tháng
IDEAL_VND = (8_000, 11_000)  # mức lý tưởng cho 3-5 video/ngày


def _claude_client(settings: Settings):
    if settings.free_only and settings.llm_provider != "gemini":
        raise ValueError("FREE_ONLY bật: đặt LLM_PROVIDER=gemini (Claude là dịch vụ trả phí)")
    if settings.llm_provider == "gemini":
        from affvid.llm import GeminiClient
        if not settings.gemini_api_key:
            raise ValueError("Thiếu GEMINI_API_KEY trong .env (LLM_PROVIDER=gemini)")
        return GeminiClient(settings.gemini_api_key, settings.gemini_model)
    import anthropic
    return anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else anthropic.Anthropic()


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


class BudgetStop(BaseException):
    """Chạm trần chi phí tháng. Kế thừa BaseException để không bị các khối 'except Exception' nuốt mất."""


def run_prototype(product_dir: Path, tts_names: list[str], lipsync_names: list[str], settings: Settings,
                  kols: list[str] | None = None, styles: list[str] | None = None, holding: bool = True,
                  music_dir: Path = MUSIC_DIR, sfx_dir: Path = SFX_DIR, store: Store | None = None) -> Path:
    """kols=None: tự chọn 1 KOL; styles=None: cả 3 kiểu mở đầu. Phần dùng chung chỉ tạo một lần."""
    product = Product.from_dir(Path(product_dir))
    candidates = [load_persona(k, persona_mod.KOL_DIR) for k in kols] if kols else load_all(persona_mod.KOL_DIR)
    for p in candidates:          # kiểm tra trước mọi lệnh gọi dịch vụ trả phí
        p.require_face()
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(settings.output_dir) / run_id
    parts = run_dir / "parts"  # file trung gian (giọng, đoạn avatar, phụ đề)
    parts.mkdir(parents=True, exist_ok=True)
    rate = settings.usd_to_vnd
    month = datetime.now().strftime("%Y-%m")
    on_add = (lambda e: store.add_cost(run_id, e.item, round(e.usd * rate), at=datetime.now().isoformat(
        timespec="seconds"))) if store is not None else None
    ledger = CostLedger(run_dir / "costs.jsonl", on_add=on_add)

    def guard() -> None:
        """Dừng trước mỗi bước tốn tiền nếu chi phí tháng đã chạm trần."""
        if store is not None and store.month_cost_vnd(month) >= settings.monthly_budget_vnd:
            raise BudgetStop(f"Đã chạm trần chi phí tháng {month} ({_vnd(settings.monthly_budget_vnd)}). "
                             "Dừng tạo video mới.")
    vnd = lambda item: ledger.total_vnd(run_id, item, usd_to_vnd=rate)  # noqa: E731
    client = _claude_client(settings)
    rng = random.Random(run_id)
    sfx = find_sfx(sfx_dir)

    rows: list[dict] = []
    shared: dict[str, int] = {}
    scripts: dict[str, list] = {}
    errors: list[str] = []
    try:
        personas = candidates if kols else [pick_kol(product, candidates, client, ledger, run_id, {})]
    except Exception as e:  # noqa: BLE001 - vẫn ghi báo cáo
        personas = []
        errors.append(f"Lỗi khi tự chọn KOL: {e}")

    try:
        for persona in personas:
            k = persona.id
            try:
                guard()
                variants = write_script_set(product, persona, client, ledger, run_id, styles=styles)
            except Exception as e:  # noqa: BLE001 - ghi lỗi, chạy tiếp KOL khác
                errors.append(f"Lỗi viết kịch bản cho {persona.name}: {e}")
                continue
            scripts[persona.name] = variants
            guard()
            hold_img = make_holding_image(persona, product, settings, Path(settings.output_dir) / "cache" / "holding",
                                          ledger, run_id) if holding else None
            intro_face = hold_img or persona.face
            base = variants[0]
            for t_name in tts_names:
                voice = persona.voices.get(t_name) or None
                audio: dict = {}
                tts_err = None
                try:
                    tts = get_tts(t_name, settings)
                    for part in ("body", "cta"):
                        guard()
                        audio[part] = tts.synthesize(getattr(base, part), parts / f"{k}_{t_name}_{part}.mp3",
                                                     ledger, run_id, f"tts:{k}:{t_name}:shared", voice=voice)
                    for sc in variants:
                        guard()
                        audio[sc.hook_style] = tts.synthesize(sc.hook, parts / f"{k}_{t_name}_hook_{sc.hook_style}.mp3",
                                                              ledger, run_id, f"tts:{k}:{t_name}:hook:{sc.hook_style}",
                                                              voice=voice)
                except Exception as e:  # noqa: BLE001
                    tts_err = str(e)
                for l_name in lipsync_names:
                    combo = f"{k}__{t_name}__{l_name}"
                    outro, lip, lip_err = None, None, tts_err
                    if lip_err is None:
                        try:
                            lip = get_lipsync(l_name, settings)
                            guard()
                            outro = lip.animate(persona.face, audio["cta"].path, parts / f"{combo}_outro.mp4",
                                                ledger, run_id, f"lip:{combo}:outro")
                        except Exception as e:  # noqa: BLE001
                            lip_err = str(e)
                    for sc in variants:
                        st = sc.hook_style
                        row = {"kol": persona.name, "combo": combo, "style": st, "holding": hold_img is not None,
                               "video": None, "duration": None, "error": lip_err}
                        if lip_err is None:
                            try:
                                guard()
                                try:
                                    intro = lip.animate(intro_face, audio[st].path, parts / f"{combo}_intro_{st}.mp4",
                                                        ledger, run_id, f"lip:{combo}:intro:{st}")
                                except Exception:  # noqa: BLE001 - ảnh cầm SP làm hỏng nhép miệng → thử ảnh mặt thường
                                    if intro_face == persona.face:
                                        raise
                                    guard()
                                    row["holding"] = False
                                    intro = lip.animate(persona.face, audio[st].path, parts / f"{combo}_intro_{st}.mp4",
                                                        ledger, run_id, f"lip:{combo}:intro:{st}")
                                v = compose_video(sc, intro, audio["body"], outro, product.images,
                                                  run_dir / f"{combo}__{st}.mp4", FONT, intro_audio=audio[st],
                                                  outro_audio=audio["cta"], music=pick_music(music_dir, rng), sfx=sfx)
                                row.update(video=v.path.name, duration=v.duration_s)
                            except Exception as e:  # noqa: BLE001
                                row["error"] = str(e) or traceback.format_exc(limit=1)
                        sh = (vnd("kol_pick") + vnd(f"script:{k}") + vnd(f"holding:{k}")
                              + vnd(f"tts:{k}:{t_name}:shared") + vnd(f"lip:{combo}:outro"))
                        shared[combo] = sh
                        row["extra"] = vnd(f"tts:{k}:{t_name}:hook:{st}") + vnd(f"lip:{combo}:intro:{st}")
                        row["cost"] = sh + row["extra"]
                        rows.append(row)
    except BudgetStop as e:
        errors.append(str(e))

    if store is not None:
        for r in rows:
            if r["video"]:
                k, t_name, l_name = r["combo"].split("__")
                store.add_video(run_id=run_id, kol=k, product_name=product.name, affiliate_url=product.affiliate_url,
                                style=r["style"], tts=t_name, lipsync=l_name, path=(run_dir / r["video"]).resolve(),
                                cost_vnd=r["cost"], holding=r["holding"])
    report = run_dir / "report.md"
    report.write_text(_report(product, scripts, rows, shared, settings, ledger, run_id, errors), encoding="utf-8")
    return report


def _report(product, scripts, rows, shared, settings, ledger, run_id, errors) -> str:
    total = ledger.total_vnd(run_id, usd_to_vnd=settings.usd_to_vnd)
    lines = [f"# Báo cáo bản thử: {product.name}", "",
             "> Giá dịch vụ trong code là ước tính, cần đối chiếu hóa đơn thật trước khi chọn.", "",
             f"**Tổng chi phí lần chạy: {_vnd(total)}**", ""]
    lines += [f"**{e}**" for e in errors] + ([""] if errors else [])
    if shared:
        lines += ["## Phần dùng chung (kịch bản, ảnh cầm, giọng thân bài + kết, avatar kết)", ""]
        lines += [f"- {c}: {_vnd(v)}" for c, v in shared.items()] + [""]
    if rows:
        lines += ["| KOL | Tổ hợp | Kiểu mở đầu | Ảnh cầm | Video | Thời lượng | Chi phí thêm của biến thể "
                  "| Chi phí 1 video đầy đủ | Đạt ≤16.600 đ? | Video/tháng với 1 triệu | Lỗi |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ok = r["video"] is not None
        per_month = f"{settings.monthly_budget_vnd // r['cost']} video" if ok and r["cost"] else "-"
        lines.append("| {k} | {c} | {s} | {h} | {v} | {d} | {x} | {cost} | {p} | {m} | {e} |".format(
            k=r["kol"], c=r["combo"], s=r["style"], h="có" if r["holding"] else "không", v=r["video"] or "-",
            d=f"{r['duration']:.1f}s" if ok else "-", x=_vnd(r["extra"]),
            cost=_vnd(r["cost"]) + ("" if ok else " (đã tốn, không ra video)"),
            p=("Có" if r["cost"] <= PASS_VND else "Không") if ok else "-",
            m=per_month, e=(r["error"] or "").replace("|", "/").replace("\n", " ")))
    for name, variants in scripts.items():
        v0 = variants[0]
        lines += ["", f"## Kịch bản của {name}", "", f"**Tiêu đề:** {v0.title_text}", ""]
        lines += [f"**Mở đầu ({v.hook_style}):** {v.hook}" for v in variants]
        lines += ["", f"**Thân bài:** {v0.body}", "", f"**Kêu gọi:** {v0.cta}", "",
                  f"**Từ khóa tô màu:** {', '.join(v0.highlights) or '-'}", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="affvid.prototype", description="Chạy bản thử video avatar")
    ap.add_argument("product_dir", type=Path)
    # Mặc định là cấu hình rẻ nhất: 1 giọng, 1 avatar, 1 kiểu mở đầu. Muốn so sánh thì truyền thêm.
    ap.add_argument("--tts", nargs="+", default=["korva"])
    ap.add_argument("--lipsync", nargs="+", default=["still"])
    ap.add_argument("--styles", nargs="+", default=["van_de_giai_phap"], choices=list(HOOK_STYLES),
                    help="kiểu câu mở đầu (mặc định 1 kiểu; truyền cả 3 để thử A/B)")
    ap.add_argument("--holding", action="store_true", help="ghép ảnh KOL cầm sản phẩm (fal, tốn tiền)")
    ap.add_argument("--kol", nargs="+", default=None, help="id KOL (linh minh). Bỏ trống = tự chọn theo sản phẩm")
    a = ap.parse_args(argv)
    settings = load_settings()
    store = Store(settings.db_path)
    month = datetime.now().strftime("%Y-%m")
    if store.month_cost_vnd(month) >= settings.monthly_budget_vnd:
        print(f"Đã chạm trần chi phí tháng {month} ({settings.monthly_budget_vnd:,} đ). Không tạo video mới.",
              file=sys.stderr)
        return 3
    try:
        report = run_prototype(a.product_dir, a.tts, a.lipsync, settings, kols=a.kol, styles=a.styles,
                               holding=a.holding, store=store)
    except (FileNotFoundError, ValueError) as e:  # thiếu ảnh mặt, KOL không tồn tại, sản phẩm thiếu ảnh...
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    print(f"Báo cáo: {report}")
    return 0 if any(report.parent.glob("*.mp4")) else 1


if __name__ == "__main__":
    sys.exit(main())
