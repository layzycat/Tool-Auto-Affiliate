"""Web duyệt video + thống kê, chạy trên máy (127.0.0.1:8787), mở ra tên miền qua Cloudflare Tunnel.

Chạy:  uv run python -m affvid.web
"""
from __future__ import annotations

import html
from datetime import date, datetime
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse

from affvid import actions
from affvid.config import Settings, load_settings
from affvid.store import Store
from affvid.telegram import STYLE_NAMES

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#16181d;--muted:#5d6470;--line:#e3e6eb;--ok:#14804a;--bad:#c0362c;--accent:#e8590c}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--card:#1b1e23;--ink:#eceef1;--muted:#9aa1ad;--line:#2b2f36}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,sans-serif}
header{position:sticky;top:0;background:var(--card);border-bottom:1px solid var(--line);padding:12px 16px;display:flex;gap:16px;align-items:center}
header b{flex:1}a{color:var(--accent);text-decoration:none}main{max-width:720px;margin:0 auto;padding:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:16px}
video{width:100%;max-height:70vh;border-radius:8px;background:#000}.meta{color:var(--muted);font-size:14px;margin:8px 0}
.row{display:flex;gap:8px;flex-wrap:wrap}button{flex:1;min-height:48px;border:0;border-radius:10px;font-size:16px;font-weight:600;cursor:pointer}
button:active{transform:translateY(1px)}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
html,body{overflow-x:clip}
.ok{background:var(--ok);color:#fff}.bad{background:var(--bad);color:#fff}.redo{background:var(--line);color:var(--ink)}
.msg{background:#fff3bf;color:#3d3200;padding:10px 14px;border-radius:10px;margin-bottom:16px}.err{color:var(--bad);font-size:14px}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:8px;border-bottom:1px solid var(--line);text-align:right}
td:first-child,th:first-child{text-align:left}.bar{height:12px;background:var(--line);border-radius:6px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--accent)}label{display:block;margin:8px 0 4px;color:var(--muted);font-size:14px}
input,select{width:100%;min-height:44px;font-size:16px;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}
"""


def _e(x) -> str:
    return html.escape(str(x))


def _vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " đ"


def _num(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _page(title: str, body: str, msg: str | None = None) -> HTMLResponse:
    m = f'<div class="msg">{_e(msg)}</div>' if msg else ""
    return HTMLResponse(f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{_e(title)}</title><style>{CSS}</style></head>
<body><header><b>Deal cùng Linh &amp; Minh</b><a href="/">Chờ duyệt</a><a href="/stats">Thống kê</a></header>
<main>{m}{body}</main></body></html>""")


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
    def queue(msg: str | None = None):
        rows = store.list("pending") + store.list("approved")
        if not rows:
            return _page("Chờ duyệt", "<p>Không có video nào đang chờ duyệt.</p>", msg)
        cards = []
        for r in rows:
            err = f'<div class="err">Lỗi: {_e(r.error)}</div>' if r.error else ""
            state = "Chờ duyệt" if r.status == "pending" else "Đã duyệt, chưa đăng"
            cards.append(f"""<div class="card"><video controls preload="metadata" src="/media/{r.id}"></video>
<div class="meta">#{r.id} · <b>{_e(r.product_name)}</b><br>{_e(actions.KOL_NAMES.get(r.kol, r.kol))} ·
{_e(STYLE_NAMES.get(r.style, r.style))} · {_vnd(r.cost_vnd)} · Ảnh cầm: {'có' if r.holding else 'không'} · {state}</div>{err}
<div class="row"><form method="post" action="/videos/{r.id}/approve" style="flex:1;display:flex"><button class="ok">Đăng</button></form>
<form method="post" action="/videos/{r.id}/reject" style="flex:1;display:flex"><button class="bad">Bỏ</button></form>
<form method="post" action="/videos/{r.id}/redo" style="flex:1;display:flex"><button class="redo">Làm lại mở đầu</button></form></div></div>""")
        return _page("Chờ duyệt", "".join(cards), msg)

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
        summ = store.stats_summary()
        names = {"by_kol": ("Theo KOL", lambda k: actions.KOL_NAMES.get(k, k)),
                 "by_style": ("Theo kiểu mở đầu", lambda k: STYLE_NAMES.get(k, k)),
                 "by_platform": ("Theo nền tảng", lambda k: k)}
        tables = []
        for key, (title, label) in names.items():
            body = "".join(f"<tr><td>{_e(label(k))}</td><td>{_num(v['views'])}</td><td>{_num(v['clicks'])}</td>"
                           f"<td>{v['orders']}</td><td>{_vnd(v['commission_vnd'])}</td></tr>" for k, v in summ[key].items())
            tables.append(f'<div class="card"><b>{title}</b><table><tr><th></th><th>Lượt xem</th><th>Bấm link</th>'
                          f'<th>Đơn</th><th>Hoa hồng</th></tr>{body or "<tr><td>Chưa có số liệu</td></tr>"}</table></div>')
        vids = "".join(f'<option value="{v.id}">#{v.id} {_e(v.product_name)}</option>'
                       for v in store.list("posted") + store.list("approved"))
        form = f"""<div class="card"><b>Nhập số liệu</b><form method="post" action="/stats">
<label>Video</label><select name="video_id">{vids}</select>
<label>Nền tảng</label><select name="platform"><option>facebook</option><option>tiktok</option><option>youtube</option></select>
<label>Ngày</label><input type="date" name="date" value="{date.today().isoformat()}">
<label>Lượt xem</label><input type="number" name="views" min="0" value="0">
<label>Bấm link</label><input type="number" name="clicks" min="0" value="0">
<label>Đơn</label><input type="number" name="orders" min="0" value="0">
<label>Hoa hồng (đ)</label><input type="number" name="commission_vnd" min="0" value="0">
<div class="row" style="margin-top:12px"><button class="ok">Lưu</button></div></form></div>"""
        head = (f'<div class="card"><b>Chi phí AI tháng {month}</b><div class="meta">{_vnd(cost)} / {_vnd(budget)} ({pct}%)'
                f'</div><div class="bar"><i style="width:{pct}%"></i></div></div>')
        return _page("Thống kê", head + "".join(tables) + form, msg)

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
