"""Trang link sản phẩm tĩnh (deploy lên Cloudflare Pages). Video TikTok/YouTube nói "sản phẩm số N".

Chạy:  uv run python -m affvid.linkpage   → output/linkpage/index.html
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

from affvid import actions
from affvid.config import load_settings
from affvid.store import Store

PAGE = """<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Deal cùng Linh &amp; Minh: Danh mục sản phẩm</title>
<meta name="robots" content="noindex"><meta name="description" content="Danh sách sản phẩm đã được Linh và Minh giới thiệu, có link tiếp thị liên kết."><style>
/* Hallmark · checked: 2026-11-23 · genre: editorial (inferred) · floor: 0 FAIL · built: the project · redesign: polish · v2.0.0 */
/* Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V4 · weakest: V, single-column catalog list; added numbered ticket badge and KOL filter bar */
:root{{
  color-scheme:light dark;
  --font-sans:"Be Vietnam Pro",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --font-mono:ui-monospace,"SFMono-Regular",Menlo,Monaco,Consolas,monospace;
  --bg:#faf6f0;
  --card:#fefcf9;
  --raised:#f2ebe1;
  --ink:#1d1b19;
  --ink-2:#4f4942;
  --muted:#6b645d;
  --accent:#c2410c;
  --accent-ink:#fefcf9;
  --line:#e8dfd3;
  --selection:#fed7aa;
  --selection-ink:#1d1b19;
}}
@media (prefers-color-scheme:dark){{:root{{
  --bg:#151312;
  --card:#1f1c1a;
  --raised:#2a2623;
  --ink:#f3eee9;
  --ink-2:#c2bab2;
  --muted:#a59d95;
  --accent:#c2410c;
  --accent-ink:#fefcf9;
  --line:#2e2925;
  --selection:#7c2d12;
  --selection-ink:#fefcf9;
}}}}
*{{box-sizing:border-box}}
html,body{{overflow-x:clip;margin:0;background:var(--bg);color:var(--ink);font-family:var(--font-sans);font-size:16px;line-height:1.5;caret-color:var(--accent);scrollbar-color:var(--muted) var(--bg)}}
::selection{{background:var(--selection);color:var(--selection-ink)}}
main{{max-width:600px;margin:0 auto;padding:24px 16px 48px}}
header{{padding-bottom:16px;margin-bottom:16px;border-bottom:1px solid var(--line)}}
.brand-row{{display:flex;align-items:center;gap:12px;margin-bottom:8px}}
.mark{{width:36px;height:36px;border-radius:8px;background:var(--accent);color:var(--accent-ink);display:inline-flex;align-items:center;justify-content:center;font-weight:600;font-size:14px;flex:none}}
h1{{font-size:24px;line-height:1.2;margin:0;text-wrap:balance;overflow-wrap:break-word;min-width:0}}
.note{{color:var(--muted);font-size:13px;margin:0;line-height:1.45}}
.controls{{display:grid;gap:12px;margin-bottom:16px}}
input{{width:100%;min-height:44px;font-family:var(--font-sans);font-size:16px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink)}}
.filters{{display:flex;gap:8px;flex-wrap:wrap}}
.chip{{min-height:36px;padding:8px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink-2);font-family:var(--font-sans);font-size:13px;font-weight:500;cursor:pointer}}
.chip[aria-pressed="true"]{{background:var(--raised);color:var(--ink);font-weight:600}}
.list{{display:grid;gap:12px}}
.item{{display:flex;align-items:center;gap:12px;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:12px 16px}}
.ticket{{display:flex;flex-direction:column;gap:4px;min-width:72px}}
.no{{font-family:var(--font-mono);font-weight:600;color:var(--accent);font-size:15px;font-variant-numeric:tabular-nums}}
.kol{{font-size:12px;color:var(--muted)}}
.name{{flex:1;font-weight:500;color:var(--ink);overflow-wrap:break-word;min-width:0}}
a.btn{{background:var(--accent);color:var(--accent-ink);text-decoration:none;font-weight:600;font-size:14px;padding:8px 16px;min-height:40px;border-radius:8px;white-space:nowrap;display:inline-flex;align-items:center;justify-content:center}}
button:active,a.btn:active,.chip:active{{transform:translateY(1px)}}
button:disabled,input:disabled,[aria-disabled="true"]{{opacity:.5;cursor:not-allowed}}
:focus-visible{{outline:3px solid var(--accent);outline-offset:2px}}
.empty{{text-align:center;padding:32px 16px;background:var(--card);border:1px solid var(--line);border-radius:12px;color:var(--muted)}}
</style></head><body><main>
<header><div class="brand-row"><span class="mark" aria-hidden="true">LM</span><h1>Deal cùng Linh &amp; Minh</h1></div>
<p class="note">Trang có link tiếp thị liên kết: mình nhận hoa hồng khi bạn mua qua link, giá không đổi. Linh và Minh là nhân vật AI.</p></header>
<div class="controls">
<input id="q" type="search" inputmode="search" aria-label="Tìm theo số hoặc tên sản phẩm" placeholder="Nhập số sản phẩm trong video (ví dụ 23) hoặc tên sản phẩm">
<div class="filters" role="group" aria-label="Lọc theo KOL">
<button type="button" class="chip" data-kol="all" aria-pressed="true">Tất cả sản phẩm</button>
<button type="button" class="chip" data-kol="linh" aria-pressed="false">Linh giới thiệu</button>
<button type="button" class="chip" data-kol="minh" aria-pressed="false">Minh giới thiệu</button>
</div></div>
<div class="list">{items}</div>
</main><script>
(function(){{
  const q = document.getElementById('q');
  const chips = document.querySelectorAll('.chip');
  let activeKol = 'all';
  function filter(){{
    const v = (q.value || '').trim().toLowerCase();
    document.querySelectorAll('.item').forEach(function(el){{
      const no = (el.dataset.no || '').toLowerCase();
      const name = (el.dataset.name || '').toLowerCase();
      const kol = el.dataset.kol || '';
      const matchText = !v || no === v || ('số ' + no) === v || name.includes(v);
      const matchKol = activeKol === 'all' || kol === activeKol;
      el.style.display = (matchText && matchKol) ? '' : 'none';
    }});
  }}
  q.addEventListener('input', filter);
  chips.forEach(function(c){{
    c.addEventListener('click', function(){{
      activeKol = c.dataset.kol || 'all';
      chips.forEach(function(x){{ x.setAttribute('aria-pressed', x === c ? 'true' : 'false'); }});
      filter();
    }});
  }});
}})();
</script></body></html>"""


def build_linkpage(store: Store, out_dir: Path) -> Path:
    rows = sorted(store.list("posted"), key=lambda r: r.id, reverse=True)
    items = "".join(
        f'<div class="item" data-no="{r.id}" data-kol="{html.escape(r.kol, quote=True)}" data-name="{html.escape(r.product_name, quote=True)}">'
        f'<div class="ticket"><span class="no">Số {r.id}</span>'
        f'<span class="kol">KOL {html.escape(actions.KOL_NAMES.get(r.kol, r.kol))}</span></div>'
        f'<span class="name">{html.escape(r.product_name)}</span>'
        f'<a class="btn" href="{html.escape(r.affiliate_url, quote=True)}" rel="nofollow sponsored noopener" target="_blank">'
        f"Xem trên Shopee</a></div>" for r in rows) or '<div class="empty"><p>Chưa có sản phẩm nào.</p></div>'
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
