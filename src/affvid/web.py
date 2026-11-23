"""Web duyệt video + thống kê, chạy trên máy (127.0.0.1:8787), mở ra tên miền qua Cloudflare Tunnel.

Chạy:  uv run python -m affvid.web
"""
from __future__ import annotations

import html
from datetime import date, datetime
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response

from affvid import actions, persona
from affvid.config import Settings, load_settings
from affvid.store import Store, VideoRow
from affvid.telegram import STYLE_NAMES

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
# Logo: khung video dọc 9:16 với nút phát, cùng nguồn với assets/logo/affvid-mark.svg.
LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="32" height="32" aria-hidden="true">'
            '<rect width="64" height="64" rx="14" fill="#fb923c"/>'
            '<rect x="19" y="11" width="26" height="42" rx="5" fill="none" stroke="#111316" stroke-width="4"/>'
            '<path d="M29 24.5 L39 31 L29 37.5 Z" fill="#111316"/></svg>')
FAVICON = "data:image/svg+xml," + quote(LOGO_SVG)
STATUS_LABELS = {
    "pending": "Chờ duyệt",
    "approved": "Đã duyệt, chưa đăng",
    "posted": "Đã đăng",
    "redo": "Cần làm lại mở đầu",
    "rejected": "Đã bỏ",
    "posting": "Đang đăng",
}
FILTER_TABS = (
    ("queue", "Cần xử lý"),
    ("pending", "Chờ duyệt"),
    ("approved", "Đã duyệt"),
    ("posted", "Đã đăng"),
    ("redo", "Làm lại"),
    ("rejected", "Đã bỏ"),
    ("all", "Tất cả"),
)

CSS = """/* Hallmark · shape: app screen · genre: editorial · theme: studio-ledger · contrast: pass · v2.0.0 */
/* Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V4 · weakest: V, ledger tables share hairline rules; contrasted 9:16 screening bay against paper sheet */
:root{
  color-scheme:light dark;
  --font-sans:"Be Vietnam Pro",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  --font-mono:ui-monospace,"SFMono-Regular",Menlo,Monaco,Consolas,monospace;
  --bg:#f6f4ef;
  --surface:#fcfbf8;
  --raised:#eeeae1;
  --ink:#181715;
  --ink-2:#49453f;
  --muted:#635d54;
  --line:#ded9ce;
  --accent:#c2410c;
  --accent-ink:#fcfbf8;
  --ok:#146c43;
  --ok-ink:#fcfbf8;
  --bad:#b91c1c;
  --bad-ink:#fcfbf8;
  --msg:#f3e8c8;
  --msg-ink:#3b2d0a;
  --selection:#fed7aa;
  --selection-ink:#181715;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#121211;
    --surface:#1a1918;
    --raised:#242220;
    --ink:#eeeae2;
    --ink-2:#c2bcb0;
    --muted:#968f84;
    --line:#2e2c28;
    --accent:#c2410c;
    --accent-ink:#fcfbf8;
    --ok:#146c43;
    --ok-ink:#fcfbf8;
    --bad:#b91c1c;
    --bad-ink:#fcfbf8;
    --msg:#2d2412;
    --msg-ink:#f6e3b4;
    --selection:#7c2d12;
    --selection-ink:#fcfbf8;
  }
}
:root[data-theme="dark"]{
  --bg:#121211;
  --surface:#1a1918;
  --raised:#242220;
  --ink:#eeeae2;
  --ink-2:#c2bcb0;
  --muted:#968f84;
  --line:#2e2c28;
  --accent:#c2410c;
  --accent-ink:#fcfbf8;
  --ok:#146c43;
  --ok-ink:#fcfbf8;
  --bad:#b91c1c;
  --bad-ink:#fcfbf8;
  --msg:#2d2412;
  --msg-ink:#f6e3b4;
  --selection:#7c2d12;
  --selection-ink:#fcfbf8;
}
*{box-sizing:border-box}
html,body{overflow-x:clip;margin:0;background:var(--bg);color:var(--ink);font-family:var(--font-sans);font-size:15px;line-height:1.5;caret-color:var(--accent);scrollbar-color:var(--muted) var(--bg)}
::selection{background:var(--selection);color:var(--selection-ink)}
h1,h2,h3{text-wrap:balance;overflow-wrap:break-word;min-width:0;margin:0;font-weight:600;color:var(--ink)}
p{margin:0}
a{color:var(--accent);text-decoration:none}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.app{min-height:100dvh;display:flex;flex-direction:column}
.side{position:sticky;top:0;z-index:10;background:var(--surface);color:var(--ink);border-bottom:1px solid var(--line);padding:12px 16px;display:flex;flex-wrap:wrap;gap:12px;align-items:center}
.brand-wrap{display:flex;align-items:center;gap:12px;flex:1;min-width:0}
.brand-mark{width:32px;height:32px;display:inline-flex;flex:none}.brand-mark svg{display:block;width:32px;height:32px}
.brand-text{min-width:0}
.brand{display:block;font-weight:600;font-size:15px;line-height:1.2;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.brand-sub{display:block;font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
nav{display:flex;gap:4px;align-items:center;flex-wrap:wrap}
nav a{display:inline-flex;align-items:center;gap:8px;padding:8px 12px;border-radius:8px;color:var(--ink-2);font-size:14px;font-weight:500;white-space:nowrap;transition:background-color 140ms cubic-bezier(0.22,1,0.36,1),color 140ms cubic-bezier(0.22,1,0.36,1)}
nav a:hover{color:var(--ink);background:var(--raised)}
nav a[aria-current="page"]{color:var(--ink);background:var(--raised);font-weight:600}
.navcount{margin-left:4px;padding:0 8px;border-radius:8px;background:var(--accent);color:var(--accent-ink);font-size:12px;line-height:20px;font-variant-numeric:tabular-nums}
.theme-row{display:flex;align-items:center;justify-content:center;width:100%}
.theme-seg{display:inline-flex;align-items:center;gap:4px;padding:4px;border-radius:12px;background:var(--raised);border:1px solid var(--line)}
button.theme-opt{flex:none;width:32px;height:32px;min-height:32px;padding:0;border-radius:8px;border:1px solid transparent;background:transparent;color:var(--muted)}
button.theme-opt:hover{color:var(--ink)}
button.theme-opt[aria-pressed="true"]{background:var(--surface);color:var(--ink);border-color:var(--line)}
main{width:100%;max-width:1360px;margin:0 auto;padding:20px 16px 48px}
.page-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:16px;margin-bottom:20px;padding-bottom:16px;border-bottom:1px solid var(--line)}
.page-title{font-size:24px;line-height:1.2}
.page-desc{color:var(--ink-2);font-size:14px;margin-top:4px;max-width:65ch}
.msg{background:var(--msg);color:var(--msg-ink);padding:12px 16px;border-radius:8px;margin-bottom:20px;display:flex;align-items:center;gap:8px;font-weight:500}
.err{background:var(--bad);color:var(--bad-ink);font-size:14px;display:flex;align-items:center;gap:8px;padding:8px 12px;border-radius:8px;margin-bottom:12px}
.ledger{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:0 0 20px}
.tile{background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:16px;min-width:0;display:flex;flex-direction:column;gap:4px}
.lbl{color:var(--muted);font-size:13px}
.num{font-size:24px;line-height:1.15;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums;overflow-wrap:break-word}
.tile-foot{color:var(--ink-2);font-size:12px;margin-top:4px;font-variant-numeric:tabular-nums}
.toolbar{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px}
.tabs{display:flex;flex-wrap:wrap;gap:4px;background:var(--surface);padding:4px;border:1px solid var(--line);border-radius:12px}
.tab{display:inline-flex;align-items:center;gap:8px;padding:8px 12px;border-radius:8px;color:var(--ink-2);font-size:13px;font-weight:500;white-space:nowrap}
.tab:hover{color:var(--ink);background:var(--raised)}
.tab[aria-current="true"]{background:var(--raised);color:var(--ink);font-weight:600}
.tab-cnt{color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.sec{display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:18px;margin:24px 0 12px}
.sec-title{display:inline-flex;align-items:center;gap:8px}
.sec .count{color:var(--muted);font-weight:400;font-size:14px;font-variant-numeric:tabular-nums}
.card{background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
.card>b{display:block;font-weight:600;font-size:16px;margin-bottom:12px}
.grid{display:grid;gap:16px;align-items:start}
.grid>.card{margin:0}
.vcard{padding:0;overflow:hidden;display:flex;flex-direction:column}
.vstage{background:var(--raised);color:var(--ink);display:flex;align-items:center;justify-content:center;padding:12px;border-bottom:1px solid var(--line)}
.vcard video{display:block;margin:0 auto;height:min(56dvh,440px);aspect-ratio:9/16;width:auto;max-width:100%;background:var(--raised);color:var(--ink);border-radius:8px}
.vbody{padding:16px;display:flex;flex-direction:column;gap:12px;flex:1;min-width:0}
.vmeta{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.vid-no{font-family:var(--font-mono);font-size:13px;font-weight:600;color:var(--ink);padding:4px 8px;border-radius:8px;background:var(--raised);font-variant-numeric:tabular-nums}
.badge{display:inline-flex;align-items:center;gap:4px;padding:4px 8px;border-radius:8px;font-size:12px;font-weight:500;background:var(--raised);color:var(--ink-2);white-space:nowrap}
.badge.st-pending{color:var(--accent);border:1px solid var(--line)}
.badge.st-approved,.badge.st-posted{color:var(--ok);border:1px solid var(--line)}
.badge.st-rejected{color:var(--bad);border:1px solid var(--line)}
.ptitle{font-size:18px;line-height:1.35;color:var(--ink)}
.facts{list-style:none;margin:0;padding:12px;border-radius:8px;background:var(--bg);border:1px solid var(--line);display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;font-size:13px;color:var(--ink-2)}
.facts li{display:flex;align-items:center;gap:8px;min-width:0}
.facts span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pubbox{border:1px solid var(--line);border-radius:8px;background:var(--bg);padding:8px 12px}
.pubbox summary{cursor:pointer;font-size:13px;font-weight:500;color:var(--ink-2);display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 0;white-space:nowrap}
.pubbox[open] summary{margin-bottom:12px;color:var(--ink)}
.pubgrid{display:grid;gap:12px}
.pubfield label{margin:0 0 4px;font-size:12px;color:var(--muted)}
.copy-row{display:flex;gap:8px;align-items:stretch}
textarea,input,select{width:100%;min-height:40px;font-family:var(--font-sans);font-size:14px;padding:8px 12px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--ink)}
textarea{min-height:80px;resize:vertical;line-height:1.4}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.acts{margin-top:auto;padding-top:4px}
.acts form{flex:1;display:flex;margin:0}
button,.btn{flex:1;min-height:40px;padding:8px 16px;border:1px solid transparent;border-radius:8px;font-family:var(--font-sans);font-size:14px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:8px;white-space:nowrap;transition:opacity 140ms cubic-bezier(0.22,1,0.36,1),transform 140ms cubic-bezier(0.22,1,0.36,1),background-color 140ms cubic-bezier(0.22,1,0.36,1)}
button:hover,.btn:hover{opacity:.92}
button:active,.btn:active{transform:translateY(1px)}
button:disabled,input:disabled,select:disabled,textarea:disabled,[aria-disabled="true"]{opacity:.5;cursor:not-allowed}
.ok{background:var(--ok);color:var(--ok-ink)}
.bad{background:var(--bad);color:var(--bad-ink)}
.redo{background:var(--raised);color:var(--ink);border-color:var(--line)}
.ghost{flex:none;background:var(--surface);color:var(--ink);border-color:var(--line);font-weight:500;font-size:13px;padding:8px 12px}
.ghost:hover{background:var(--raised)}
.ic{flex:none}
.bar{height:8px;background:var(--raised);border-radius:4px;overflow:hidden;margin-top:8px}
.bar i{display:block;height:100%;background:var(--accent)}
table{width:100%;border-collapse:collapse;font-size:14px}
td,th{padding:8px 12px;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums}
th{font-weight:500;color:var(--muted);font-size:13px}
td:first-child,th:first-child{text-align:left;padding-left:0}
td:last-child,th:last-child{padding-right:0}
label{display:block;margin:8px 0 4px;color:var(--ink-2);font-size:13px;font-weight:500}
.form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.form-full{grid-column:1 / -1}
.empty{text-align:center;padding:48px 16px;color:var(--muted)}
.empty svg{width:36px;height:36px;margin-bottom:12px}
.hint{font-size:13px;margin-top:4px;color:var(--muted)}
.kol-card{display:flex;flex-direction:column;gap:12px}
.kol-head{display:flex;align-items:center;justify-content:space-between;gap:12px}
.kol-avatar{width:44px;height:44px;border-radius:12px;background:var(--raised);color:var(--ink);border:1px solid var(--line);display:inline-flex;align-items:center;justify-content:center;font-weight:600;font-size:18px;flex:none}
.kol-quote{padding:12px;border-radius:8px;background:var(--bg);border:1px solid var(--line);color:var(--ink);font-size:14px;margin:0}
.tag-list{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0;margin:0}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:0.01ms !important;transition-duration:0.01ms !important}
}
@media (min-width:800px){
  .ledger{grid-template-columns:repeat(4,minmax(0,1fr))}
  .grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .vcard.featured{display:grid;grid-template-columns:300px minmax(0,1fr)}
  .vcard.featured .vstage{border-bottom:0;border-right:1px solid var(--line);padding:16px}
  .vcard.featured video{height:min(68dvh,540px)}
  .vcard.featured .vbody{padding:24px}
}
@media (min-width:960px){
  .app{display:grid;grid-template-columns:240px minmax(0,1fr)}
  .side{height:100dvh;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:16px;border-bottom:0;border-right:1px solid var(--line);padding:20px 16px}
  .brand-wrap{flex:none;padding:4px 4px 12px;border-bottom:1px solid var(--line)}
  nav{flex-direction:column;align-items:stretch;gap:4px}
  nav a{display:flex;padding:8px 12px}
  .navcount{margin-left:auto}
  .side-foot{margin-top:auto;display:flex;flex-direction:column;gap:8px;padding-top:12px;border-top:1px solid var(--line)}
  main{padding:28px 32px 64px}
}
"""

JS = """
(function(){
  const root = document.documentElement;
  const opts = document.querySelectorAll('.theme-opt');
  function applyTheme(mode, persist){
    const m = (mode === 'light' || mode === 'dark') ? mode : 'system';
    if (m === 'system') {
      root.removeAttribute('data-theme');
      if (persist) localStorage.removeItem('affvid-theme');
    } else {
      root.setAttribute('data-theme', m);
      if (persist) localStorage.setItem('affvid-theme', m);
    }
    opts.forEach(function(b){
      b.setAttribute('aria-pressed', b.getAttribute('data-theme-set') === m ? 'true' : 'false');
    });
  }
  applyTheme(localStorage.getItem('affvid-theme') || 'system', false);
  opts.forEach(function(b){
    b.addEventListener('click', function(){
      applyTheme(b.getAttribute('data-theme-set') || 'system', true);
    });
  });
  document.querySelectorAll('.copy-btn').forEach(function(b){
    b.addEventListener('click', function(){
      const id = b.getAttribute('data-copy');
      const el = document.getElementById(id);
      if (!el) return;
      const val = el.value || el.textContent || '';
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(val);
      } else {
        el.select();
        document.execCommand('copy');
      }
      const orig = b.innerHTML;
      b.textContent = 'Đã sao chép';
      setTimeout(function(){ b.innerHTML = orig; }, 1500);
    });
  });
})();
"""


def _e(x) -> str:
    return html.escape(str(x))


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


def _num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


ICONS = {
    "inbox": '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    "chart": '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18M6 6l12 12"/>',
    "refresh": '<path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "alert": '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    "layers": '<path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="m2 17 10 5 10-5M2 12l10 5 10-5"/>',
    "coins": '<path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
    "image": '<rect x="3" height="18" width="18" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21"/>',
    "copy": '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><line x1="8" x2="16" y1="20" y2="20"/><line x1="12" x2="12" y1="16" y2="20"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2m-7.07-14.07 1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
}
NAV = (
    ("queue", "/", "inbox", "Chờ duyệt"),
    ("kols", "/kols", "user", "Hồ sơ KOL"),
    ("stats", "/stats", "chart", "Thống kê"),
)


def _icon(name: str) -> str:
    return (f'<svg class="ic" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" '
            f'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def _card(r: VideoRow, featured: bool = False) -> str:
    state = STATUS_LABELS.get(r.status, r.status)
    kol_name = actions.KOL_NAMES.get(r.kol, r.kol)
    style_name = STYLE_NAMES.get(r.style, r.style)
    err = f'<p class="err" role="alert">{_icon("alert")}<span>Lỗi: {_e(r.error)}</span></p>' if r.error else ""
    facts = [
        ("user", f"KOL: {kol_name}"),
        ("layers", f"Mở đầu: {style_name}"),
        ("coins", f"Chi phí: {_vnd(r.cost_vnd)}"),
        ("image", "Có ảnh cầm SP" if r.holding else "Ảnh mặt gốc"),
    ]
    items = "".join(f"<li>{_icon(ic)}<span>{_e(text)}</span></li>" for ic, text in facts)
    cls = "card vcard featured" if featured else "card vcard"
    open_attr = " open" if featured else ""
    cap = _e(actions.caption_for(r))
    cmt = _e(actions.first_comment(r))
    return (
        f'<article class="{cls}">'
        f'<div class="vstage"><video controls preload="metadata" poster="/poster/{r.id}.svg" src="/media/{r.id}" '
        f'aria-label="Video #{r.id}: {_e(r.product_name)}"></video></div>'
        f'<div class="vbody">'
        f'<div class="vmeta"><span class="vid-no">#{r.id}</span>'
        f'<span class="badge st-{_e(r.status)}">{_e(state)}</span>'
        f'<span class="badge">KOL {_e(kol_name)}</span>'
        f'<span class="badge">{_e(style_name)}</span></div>'
        f'<h3 class="ptitle">{_e(r.product_name)}</h3>'
        f'<ul class="facts">{items}</ul>{err}'
        f'<details class="pubbox"{open_attr}><summary><span>Hộp đăng tay &amp; sao chép caption</span>'
        f'<span class="tab-cnt">TikTok / Shorts / Reels</span></summary>'
        f'<div class="pubgrid">'
        f'<div class="pubfield"><label for="cap-{r.id}">Caption kèm nhãn AI &amp; tiếp thị liên kết</label>'
        f'<textarea id="cap-{r.id}" readonly rows="3">{cap}</textarea></div>'
        f'<div class="pubfield"><label for="cmt-{r.id}">Bình luận đầu tiên (Link Shopee)</label>'
        f'<div class="copy-row"><input id="cmt-{r.id}" type="text" readonly value="{cmt}">'
        f'<button type="button" class="btn ghost copy-btn" data-copy="cmt-{r.id}">{_icon("copy")}Chép link</button></div></div>'
        f'<div class="row">'
        f'<button type="button" class="btn ghost copy-btn" data-copy="cap-{r.id}">{_icon("copy")}Sao chép caption</button>'
        f'<a class="btn ghost" href="/media/{r.id}" download="video-{r.id}-{_e(r.kol)}.mp4">{_icon("download")}Tải MP4</a>'
        f'<a class="btn ghost" href="{_e(r.affiliate_url)}" target="_blank" rel="nofollow sponsored noopener">Mở Shopee</a>'
        f'</div></div></details>'
        f'<div class="row acts">'
        f'<form method="post" action="/videos/{r.id}/approve"><button type="submit" class="ok">{_icon("check")}Đăng</button></form>'
        f'<form method="post" action="/videos/{r.id}/redo"><button type="submit" class="redo">{_icon("refresh")}Làm lại mở đầu</button></form>'
        f'<form method="post" action="/videos/{r.id}/reject"><button type="submit" class="bad">{_icon("x")}Bỏ</button></form>'
        f'</div></div></article>'
    )


def _page(title: str, body: str, msg: str | None = None, active: str = "queue", badge: int = 0) -> HTMLResponse:
    m = f'<div class="msg" role="status">{_icon("check")}<span>{_e(msg)}</span></div>' if msg else ""
    links = "".join(
        f'<a href="{href}"{prefix}>{_icon(ic)}{label}{count}</a>'
        for key, href, ic, label in NAV
        for prefix in [' aria-current="page"' if key == active else ""]
        for count in [f'<span class="navcount">{badge}</span>' if key == "queue" and badge else ""]
    )
    return HTMLResponse(f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Phòng duyệt video affiliate AI và bảng thống kê chi phí của kênh Deal cùng Linh và Minh.">
<link rel="icon" href="{FAVICON}"><title>{_e(title)}: Deal cùng Linh &amp; Minh</title><style>{CSS}</style></head>
<body><div class="app"><aside class="side">
<div class="brand-wrap"><span class="brand-mark">{LOGO_SVG}</span>
<div class="brand-text"><b class="brand">Deal cùng Linh &amp; Minh</b><span class="brand-sub">Creator Studio 9:16</span></div></div>
<nav aria-label="Chính">{links}</nav>
<div class="side-foot"><div class="theme-row">
<div class="theme-seg" role="group" aria-label="Chế độ giao diện">
<button type="button" class="theme-opt" data-theme-set="system" aria-pressed="true" aria-label="Theo hệ thống" title="Theo hệ thống">{_icon("monitor")}</button>
<button type="button" class="theme-opt" data-theme-set="light" aria-pressed="false" aria-label="Giao diện sáng" title="Giao diện sáng">{_icon("sun")}</button>
<button type="button" class="theme-opt" data-theme-set="dark" aria-pressed="false" aria-label="Giao diện tối" title="Giao diện tối">{_icon("moon")}</button>
</div></div></div>
</aside><main>{m}{body}</main></div><script>{JS}</script></body></html>""")


def _allowed_origins(settings: Settings) -> set[str]:
    out = {"http://localhost", "http://127.0.0.1", "http://localhost:8787", "http://127.0.0.1:8787"}
    if settings.web_domain:
        out.add(f"https://{settings.web_domain}")
    return out


def _jwt_ok(token: str, settings: Settings, jwks_client) -> str | None:
    """Trả email trong token Cloudflare Access nếu chữ ký và audience hợp lệ."""
    import jwt
    try:
        key = jwks_client.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=settings.cf_access_aud,
                            issuer=f"https://{settings.cf_access_team_domain}")
        return (claims.get("email") or "").strip().lower()
    except Exception:  # noqa: BLE001 - token sai/hết hạn/không đọc được → từ chối
        return None


def create_app(store: Store, settings: Settings, jwks_client=None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    if jwks_client is None and settings.cf_access_team_domain:
        import jwt
        jwks_client = jwt.PyJWKClient(f"https://{settings.cf_access_team_domain}/cdn-cgi/access/certs")
    origins = _allowed_origins(settings)

    @app.middleware("http")
    async def access_guard(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0] if not (request.headers.get("host") or "").startswith("[") \
            else (request.headers.get("host") or "").split("]")[0] + "]"
        deny = PlainTextResponse("Không có quyền truy cập", status_code=403)
        # Chặn trang web lạ bấm hộ nút (CSRF): mọi POST phải đến từ chính trang này.
        if request.method == "POST":
            origin = request.headers.get("origin")
            if (origin and origin not in origins) or request.headers.get("sec-fetch-site") == "cross-site":
                return deny
        via_tunnel = "cf-ray" in request.headers or "cf-connecting-ip" in request.headers
        if host in LOCAL_HOSTS and not via_tunnel:
            return await call_next(request)
        allowed = (settings.web_allowed_email or "").strip().lower()
        if not (settings.web_domain and host == settings.web_domain and allowed):
            return deny
        if not (settings.cf_access_aud and jwks_client is not None):
            return deny  # chưa cấu hình Cloudflare Access thì không mở ra tên miền
        email = _jwt_ok(request.headers.get("cf-access-jwt-assertion") or "", settings, jwks_client)
        return await call_next(request) if email == allowed else deny

    @app.get("/", response_class=HTMLResponse)
    def queue(msg: str | None = None, status: str = "queue", kol: str = "all"):
        all_rows = list(reversed(store.list()))
        counts = {
            "queue": sum(1 for r in all_rows if r.status in ("pending", "approved")),
            "pending": sum(1 for r in all_rows if r.status == "pending"),
            "approved": sum(1 for r in all_rows if r.status == "approved"),
            "posted": sum(1 for r in all_rows if r.status == "posted"),
            "redo": sum(1 for r in all_rows if r.status == "redo"),
            "rejected": sum(1 for r in all_rows if r.status == "rejected"),
            "all": len(all_rows),
        }
        status = status if status in counts else "queue"
        kol = kol if kol in ("all", "linh", "minh") else "all"
        if status == "queue":
            rows = [r for r in all_rows if r.status in ("pending", "approved")]
        elif status == "all":
            rows = all_rows
        else:
            rows = [r for r in all_rows if r.status == status]
        if kol != "all":
            rows = [r for r in rows if r.kol == kol]

        month = datetime.now().strftime("%Y-%m")
        cost = store.month_cost_vnd(month)
        budget = settings.monthly_budget_vnd
        pct = min(100, round(cost * 100 / budget)) if budget else 0

        head = (
            '<div class="page-head"><div><h1 class="page-title">Phòng duyệt video 9:16</h1>'
            '<p class="page-desc">Xem trước video ứng viên của Linh và Minh, sao chép caption để đăng tay hoặc duyệt đăng thẳng lên Facebook Page</p></div></div>'
        )
        summary = (
            '<div class="ledger">'
            f'<div class="tile"><span class="lbl">Chờ duyệt</span><span class="num">{counts["pending"]}</span>'
            f'<span class="tile-foot">{counts["approved"]} video đã duyệt chờ đăng</span></div>'
            f'<div class="tile"><span class="lbl">Đã xuất bản</span><span class="num">{counts["posted"]}</span>'
            f'<span class="tile-foot">{counts["redo"]} video chờ làm lại mở đầu</span></div>'
            f'<div class="tile"><span class="lbl">Chi phí AI tháng {month}</span><span class="num">{_vnd(cost)}</span>'
            f'<span class="tile-foot">{pct}% trần {_vnd(budget)}</span></div>'
            f'<div class="tile"><span class="lbl">Tổng kho video</span><span class="num">{counts["all"]}</span>'
            f'<span class="tile-foot">Linh &amp; Minh thay phiên</span></div></div>'
        )
        status_tabs = "".join(
            f'<a class="tab" href="/?status={k}&amp;kol={kol}"{" aria-current=\"true\"" if k == status else ""}>'
            f'{label}<span class="tab-cnt">{counts[k]}</span></a>'
            for k, label in FILTER_TABS
        )
        kol_tabs = "".join(
            f'<a class="tab" href="/?status={status}&amp;kol={k}"{" aria-current=\"true\"" if k == kol else ""}>{label}</a>'
            for k, label in (("all", "Tất cả KOL"), ("linh", "Linh"), ("minh", "Minh"))
        )
        toolbar = f'<div class="toolbar"><div class="tabs" role="tablist" aria-label="Lọc trạng thái">{status_tabs}</div><div class="tabs" aria-label="Lọc KOL">{kol_tabs}</div></div>'

        if not rows:
            empty = (
                f'<div class="card empty">{_icon("inbox")}<p>Chưa có video nào trong danh mục này.</p>'
                '<p class="hint">Video mới sẽ hiện ở đây ngay khi bản thử hoặc bot tạo xong.</p></div>'
            )
            return _page("Chờ duyệt", head + summary + toolbar + empty, msg, "queue", counts["pending"])

        latest, rest = rows[0], rows[1:]
        out = [
            head,
            summary,
            toolbar,
            f'<section><h2 class="sec"><span class="sec-title">{_icon("clock")}Bàn dựng tiêu điểm</span>'
            f'<span class="count">Video #{latest.id}</span></h2>{_card(latest, featured=True)}</section>',
        ]
        if rest:
            out.append(
                f'<section><h2 class="sec"><span class="sec-title">{_icon("inbox")}Danh sách kế tiếp</span>'
                f'<span class="count">{len(rest)} video</span></h2>'
                '<div class="grid">' + "".join(_card(r) for r in rest) + "</div></section>"
            )
        return _page("Chờ duyệt", "".join(out), msg, "queue", counts["pending"])

    @app.get("/poster/{video_id}.svg")
    def poster_svg(video_id: int):
        r = store.get(video_id)
        kol_name = actions.KOL_NAMES.get(r.kol, r.kol) if r else "KOL"
        style_name = STYLE_NAMES.get(r.style, r.style) if r else "9:16"
        title = _e((r.product_name[:38] + "…") if r and len(r.product_name) > 38 else (r.product_name if r else f"Video #{video_id}"))
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 640" width="360" height="640">'
            '<rect width="360" height="640" fill="#161514"/>'
            '<rect x="24" y="24" width="312" height="592" rx="16" fill="none" stroke="#2e2c28" stroke-width="2"/>'
            f'<text x="48" y="72" fill="#ea580c" font-family="sans-serif" font-size="15" font-weight="600">#{video_id} / KOL {_e(kol_name)}</text>'
            f'<text x="48" y="100" fill="#8e877c" font-family="sans-serif" font-size="13">{_e(style_name)}</text>'
            '<circle cx="180" cy="300" r="36" fill="#242220" stroke="#ea580c" stroke-width="2"/>'
            '<polygon points="172,284 172,316 198,300" fill="#f2eee6"/>'
            f'<text x="48" y="548" fill="#f2eee6" font-family="sans-serif" font-size="16" font-weight="600">{title}</text>'
            '<text x="48" y="576" fill="#8e877c" font-family="sans-serif" font-size="12">Bấm để phát bản xem trước 9:16</text>'
            '</svg>'
        )
        return Response(content=svg, media_type="image/svg+xml")

    @app.get("/kols", response_class=HTMLResponse)
    def kols_page():
        try:
            personas = persona.load_all()
        except Exception:  # noqa: BLE001
            personas = []
        all_vids = store.list()
        summ = store.stats_summary()["by_kol"]
        cards = []
        for p in personas:
            kv = [v for v in all_vids if v.kol == p.id]
            posted_cnt = sum(1 for v in kv if v.status == "posted")
            pending_cnt = sum(1 for v in kv if v.status in ("pending", "approved"))
            st = summ.get(p.id, {"views": 0, "clicks": 0, "orders": 0, "commission_vnd": 0})
            cats = "".join(f'<li class="badge">{_e(c)}</li>' for c in p.categories)
            face_ok = "Đã có ảnh mặt gốc" if p.face.exists() else "Chưa tạo ảnh mặt gốc"
            cards.append(
                f'<article class="card kol-card">'
                f'<div class="kol-head"><div class="row"><span class="kol-avatar">{_e(p.name[0])}</span>'
                f'<div><h2 class="ptitle">{_e(p.name)} ({p.age} tuổi)</h2>'
                f'<p class="lbl">{_e(p.voice_desc)} / Xưng “{_e(p.self_ref)}”, gọi “{_e(p.audience_ref)}”</p></div></div>'
                f'<a class="btn ghost" href="/?status=all&amp;kol={_e(p.id)}">Xem {len(kv)} video</a></div>'
                f'<blockquote class="kol-quote">“{_e(p.catchphrase)}”</blockquote>'
                f'<p>{_e(p.personality)}</p>'
                f'<div><span class="lbl">Ngành hàng phụ trách</span><ul class="tag-list" style="margin-top:8px">{cats}</ul></div>'
                f'<ul class="facts">'
                f'<li>{_icon("inbox")}<span>Đang chờ xử lý: {pending_cnt}</span></li>'
                f'<li>{_icon("check")}<span>Đã đăng: {posted_cnt}</span></li>'
                f'<li>{_icon("chart")}<span>Lượt xem: {_num(st["views"])}</span></li>'
                f'<li>{_icon("coins")}<span>Hoa hồng: {_vnd(st["commission_vnd"])}</span></li>'
                f'<li>{_icon("user")}<span>Giọng FPT: {_e(p.voices.get("fpt", "mặc định"))}</span></li>'
                f'<li>{_icon("image")}<span>{_e(face_ok)}</span></li>'
                f'</ul></article>'
            )
        head = (
            '<div class="page-head"><div><h1 class="page-title">Hồ sơ hai KOL AI: Linh &amp; Minh</h1>'
            '<p class="page-desc">Hai nhân vật ảo thay phiên dẫn kênh Deal cùng Linh &amp; Minh theo đúng ngành hàng và giọng đọc cố định</p></div></div>'
        )
        pending_badge = len(store.list("pending"))
        return _page("Hồ sơ KOL", head + '<div class="grid">' + "".join(cards) + "</div>", None, "kols", pending_badge)

    @app.post("/videos/{video_id}/{action}")
    def act(video_id: int, action: str):
        fn = {"approve": lambda: actions.approve(store, settings, video_id),
              "reject": lambda: actions.reject(store, video_id),
              "redo": lambda: actions.request_redo(store, video_id)}.get(action)
        msg = fn() if fn else "Thao tác không hợp lệ"
        return RedirectResponse(f"/?msg={quote(msg)}", status_code=303)

    @app.get("/media/{video_id}")
    def media(video_id: int):
        r = store.get(video_id)
        if r is None or not r.path.exists():
            return PlainTextResponse("Không tìm thấy", status_code=404)
        return FileResponse(r.path, media_type="video/mp4")

    @app.get("/stats", response_class=HTMLResponse)
    def stats(msg: str | None = None):
        month = datetime.now().strftime("%Y-%m")
        cost, budget = store.month_cost_vnd(month), settings.monthly_budget_vnd
        pct = min(100, round(cost * 100 / budget)) if budget else 0
        remain = max(0, budget - cost)
        summ = store.stats_summary()
        tot_views = sum(v["views"] for v in summ["by_platform"].values())
        tot_clicks = sum(v["clicks"] for v in summ["by_platform"].values())
        tot_orders = sum(v["orders"] for v in summ["by_platform"].values())
        tot_comm = sum(v["commission_vnd"] for v in summ["by_platform"].values())

        names = {"by_kol": ("Hiệu quả theo KOL", lambda k: actions.KOL_NAMES.get(k, k)),
                 "by_style": ("Hiệu quả theo kiểu mở đầu", lambda k: STYLE_NAMES.get(k, k)),
                 "by_platform": ("Hiệu quả theo nền tảng", lambda k: k)}
        tables = []
        for idx, (key, (title, label)) in enumerate(names.items()):
            body = "".join(f"<tr><td>{_e(label(k))}</td><td>{_num(v['views'])}</td><td>{_num(v['clicks'])}</td>"
                           f"<td>{v['orders']}</td><td>{_vnd(v['commission_vnd'])}</td></tr>" for k, v in summ[key].items())
            cls = "card form-full" if idx == 2 else "card"
            tables.append(f'<div class="{cls}"><b>{title}</b><table><tr><th>Phân nhóm</th><th>Lượt xem</th><th>Bấm link</th>'
                          f'<th>Đơn</th><th>Hoa hồng</th></tr>{body or "<tr><td colspan=\"5\">Chưa có số liệu</td></tr>"}</table></div>')

        page_head = (
            '<div class="page-head"><div><h1 class="page-title">Thống kê hiệu quả &amp; ngân sách AI</h1>'
            '<p class="page-desc">Theo dõi chi phí tạo video so với trần tháng và đối chiếu hoa hồng theo từng KOL, kiểu câu mở đầu</p></div></div>'
        )
        ledger = (
            '<div class="ledger">'
            f'<div class="tile"><span class="lbl">Chi phí AI tháng {month}</span><span class="num">{_vnd(cost)}</span>'
            f'<span class="tile-foot">Còn lại {_vnd(remain)} / {_vnd(budget)} ({pct}%)</span>'
            f'<div class="bar"><i style="width:{pct}%"></i></div></div>'
            f'<div class="tile"><span class="lbl">Tổng lượt xem</span><span class="num">{_num(tot_views)}</span>'
            f'<span class="tile-foot">{_num(tot_clicks)} lượt bấm link affiliate</span></div>'
            f'<div class="tile"><span class="lbl">Tổng số đơn</span><span class="num">{_num(tot_orders)}</span>'
            f'<span class="tile-foot">Từ Facebook, TikTok, YouTube</span></div>'
            f'<div class="tile"><span class="lbl">Tổng hoa hồng</span><span class="num">{_vnd(tot_comm)}</span>'
            f'<span class="tile-foot">Đối chiếu báo cáo Shopee</span></div></div>'
        )
        pending_badge = len(store.list("pending"))
        return _page("Thống kê", page_head + ledger + '<div class="grid">' + "".join(tables) + "</div>", msg, "stats", pending_badge)

    @app.post("/stats", response_class=HTMLResponse)
    def add_stats(video_id: int = Form(...), platform: str = Form(...), date: str = Form(...), views: int = Form(0),
                  clicks: int = Form(0), orders: int = Form(0), commission_vnd: int = Form(0)):
        if store.get(video_id) is None:
            return stats("Không tìm thấy video")
        store.add_stat(video_id, platform, date, views=views, clicks=clicks, orders=orders, commission_vnd=commission_vnd)
        return stats("Đã lưu số liệu")

    return app


def main() -> None:
    import uvicorn
    settings = load_settings()
    uvicorn.run(create_app(Store(settings.db_path), settings), host="127.0.0.1", port=8787)


if __name__ == "__main__":
    main()
