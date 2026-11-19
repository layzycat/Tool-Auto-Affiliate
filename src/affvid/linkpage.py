"""Trang link sản phẩm tĩnh (deploy lên Cloudflare Pages). Video TikTok/YouTube nói "sản phẩm số N".

Chạy:  uv run python -m affvid.linkpage   → output/linkpage/index.html
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

from affvid.config import load_settings
from affvid.store import Store

PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Deal cùng Linh &amp; Minh</title>
<meta name="robots" content="noindex"><meta name="description" content="Danh sách sản phẩm đã được Linh và Minh giới thiệu, có link tiếp thị liên kết."><style>
:root{{--bg:#fff8f3;--card:#fff;--ink:#1d1b19;--muted:#6b645d;--accent:#c2410c;--line:#f0e2d8}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151312;--card:#1f1c1a;--ink:#f3eee9;--muted:#a59d95;--line:#2e2925}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,sans-serif}}
main{{max-width:560px;margin:0 auto;padding:20px 16px 40px}}h1{{font-size:22px;margin:0 0 4px}}
.note{{color:var(--muted);font-size:13px;margin:0 0 16px}}input{{width:100%;min-height:46px;font-size:16px;padding:10px 12px;
border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);margin-bottom:16px}}
.item{{display:flex;align-items:center;gap:12px;background:var(--card);border:1px solid var(--line);border-radius:12px;
padding:12px;margin-bottom:10px}}.no{{font-weight:600;color:var(--accent);min-width:64px}}.name{{flex:1}}
a.btn{{background:var(--accent);color:#fff;text-decoration:none;font-weight:700;padding:10px 14px;border-radius:10px;white-space:nowrap}}
button:active,a.btn:active{{transform:translateY(1px)}}
:focus-visible{{outline:3px solid var(--accent);outline-offset:2px}}
html,body{{overflow-x:clip}}
</style></head><body><main><h1>Deal cùng Linh &amp; Minh</h1>
<p class="note">Trang có link tiếp thị liên kết: mình nhận hoa hồng khi bạn mua qua link, giá không đổi.
Linh và Minh là nhân vật AI.</p>
<input id="q" type="search" inputmode="numeric" placeholder="Nhập số sản phẩm trong video, ví dụ 23">
{items}
</main><script>
document.getElementById('q').addEventListener('input',e=>{{const v=e.target.value.trim();
document.querySelectorAll('.item').forEach(el=>{{el.style.display=!v||el.dataset.no===v?'':'none'}})}});
</script></body></html>"""


def build_linkpage(store: Store, out_dir: Path) -> Path:
    rows = sorted(store.list("posted"), key=lambda r: r.id, reverse=True)
    items = "".join(
        f'<div class="item" data-no="{r.id}"><span class="no">Số {r.id}</span><span class="name">{html.escape(r.product_name)}</span>'
        f'<a class="btn" href="{html.escape(r.affiliate_url, quote=True)}" rel="nofollow sponsored noopener" target="_blank">'
        f"Xem trên Shopee</a></div>" for r in rows) or "<p>Chưa có sản phẩm nào.</p>"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "index.html"
    out.write_text(PAGE.format(items=items), encoding="utf-8")
    return out


def main() -> int:
    settings = load_settings()
    out = build_linkpage(Store(settings.db_path), Path(settings.output_dir) / "linkpage")
    print(f"Đã tạo {out}\nDeploy: npx wrangler pages deploy {out.parent} --project-name deal-linh-minh")
    return 0


if __name__ == "__main__":
    sys.exit(main())
