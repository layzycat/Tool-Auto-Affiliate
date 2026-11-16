# Affvid — Giai đoạn 2a: Kho video, Telegram bot, web duyệt/thống kê, trang link Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Video do bản thử tạo ra vào một hàng chờ; chủ dự án nhận video trên Telegram và web
(trên tên miền riêng), bấm Đăng / Bỏ / Làm lại câu mở đầu; Đăng thì lên Facebook Page (nếu đã cấu hình)
hoặc gửi file để đăng tay; báo cáo tối và cảnh báo chi phí qua Telegram; trang link sản phẩm tĩnh.

**Architecture:** SQLite (`data/affvid.db`, thư viện chuẩn `sqlite3`) là nguồn dữ liệu chung. `actions.py`
chứa thao tác duyệt/bỏ/đăng dùng chung cho bot và web. Bot Telegram gọi Bot API trực tiếp bằng `httpx`
(long polling, không thư viện ngoài). Web: FastAPI + HTML viết tay, chạy `127.0.0.1:8787`, mở ra tên miền qua
Cloudflare Tunnel, đăng nhập qua Cloudflare Access (chủ dự án tự cài theo hướng dẫn). Trang link: HTML tĩnh
build ra `output/linkpage/`, chủ dự án deploy lên Cloudflare Pages.

**Tech Stack:** + `fastapi`, `uvicorn`, `python-multipart`.

**Spec:** `docs/superpowers/specs/2026-11-16-affiliate-video-tool-design.md` (mục 7.1 bước 8–10, 7.4, 7.7)

## Global Constraints

- Bot **chỉ** xử lý tin nhắn/nút bấm từ `TELEGRAM_CHAT_ID`; tin từ chat khác bị bỏ qua (không trả lời).
- Web: request có `Host` là `WEB_DOMAIN` phải có header `Cf-Access-Authenticated-User-Email` bằng
  `WEB_ALLOWED_EMAIL`, sai/thiếu → 403. Request `localhost`/`127.0.0.1` được phép (dùng trên máy).
- Đăng Facebook chỉ khi có `FB_PAGE_ID` và `FB_PAGE_TOKEN`; bài đăng có nhãn "Nội dung do AI tạo" và dòng
  "Bài viết có link tiếp thị liên kết"; link affiliate đặt ở **bình luận đầu tiên**.
- Báo cáo tối lúc 21:00 (giờ máy). Cảnh báo chi phí tháng ở 80% và 100% trần `MONTHLY_BUDGET_VND`, mỗi mốc
  gửi **một lần** mỗi tháng.
- Trang link: mỗi video đã đăng có **số thứ tự** (id video) và tên sản phẩm + nút link; không có dữ liệu cá nhân.
- Không lưu token/key vào DB hay log.

## Review Focus

1. **Người lạ nhắn bot hoặc bấm nút** (chat id khác): không có thao tác nào xảy ra. Test ở Task 3.
2. **Bấm Đăng hai lần** (bot rồi web): video chỉ đăng một lần; lần hai báo "đã đăng". Test ở Task 2.
3. **Facebook lỗi khi đăng** (token hết hạn): trạng thái giữ "approved", lỗi gửi về Telegram, không mất video. Test ở Task 2.
4. **Truy cập web qua tên miền thiếu/ sai email Access**: 403. Test ở Task 5.
5. **Tên sản phẩm có ký tự HTML** (`<`, `&`, `"`) trên web và trang link: được escape. Test ở Task 5, Task 6.

---

### Task 1: Kho video (SQLite) + đưa kết quả bản thử vào kho

**Files:** Create `src/affvid/store.py`; Modify `src/affvid/prototype.py`, `src/affvid/config.py`; Test `tests/test_store.py`

**Interfaces:**
- Produces:
  - `Settings.db_path: Path = Path("data/affvid.db")`, `fb_page_id`, `fb_page_token: str | None`.
  - `class VideoRow(BaseModel): id: int; run_id: str; kol: str; product_name: str; affiliate_url: str; style: str; tts: str; lipsync: str; path: Path; cost_vnd: int; holding: bool; status: Literal["pending","approved","rejected","posted","redo"]; created_at: str; fb_post_id: str | None; error: str | None`
  - `class Store`: `__init__(db_path)` tạo bảng nếu chưa có; `add_video(**fields) -> int`; `get(id) -> VideoRow | None`;
    `list(status: str | None = None) -> list[VideoRow]`; `set_status(id, status, *, fb_post_id=None, error=None) -> None`;
    `add_cost(run_id, item, vnd, at: str) -> None`; `month_cost_vnd(month: str) -> int` (`"2026-11"`);
    `add_stat(video_id, platform, date, views, clicks, orders, commission_vnd)`; `stats_summary() -> dict`;
    `alert_sent(kind: str, month: str) -> bool`, `mark_alert(kind, month)`.
- `run_prototype` thêm tham số `store: Store | None = None`: mỗi video tạo thành công → `add_video(status="pending")`;
  toàn bộ ledger của lần chạy → `add_cost`. Trả `report` như cũ.

- [ ] Test thất bại: tạo/đọc/lọc theo trạng thái; tổng chi phí theo tháng; cờ cảnh báo một lần; prototype với store giả ghi đúng số video và chi phí.
- [ ] FAIL → code → PASS toàn bộ → Commit `feat: SQLite video store and run registration`

---

### Task 2: Thao tác Duyệt / Bỏ / Làm lại / Đăng (dùng chung) + đăng Facebook Page

**Files:** Create `src/affvid/actions.py`, `src/affvid/facebook.py`; Test `tests/test_actions.py`, `tests/test_facebook.py`

**Interfaces:**
- Produces:
  - `post_video(page_id, token, video: Path, description: str, first_comment: str) -> str` (post id). Upload:
    `POST https://graph-video.facebook.com/v21.0/{page_id}/videos` (multipart `source`, `description`), rồi
    `POST https://graph.facebook.com/v21.0/{video_post_id}/comments` (`message`). Lỗi → `ProviderError("facebook: ...")`.
  - `caption_for(row: VideoRow) -> str` (tiêu đề sản phẩm + "Nội dung do AI tạo" + "Bài viết có link tiếp thị liên kết").
  - `approve(store, settings, video_id) -> str` — trả thông điệp cho người dùng:
    đã `posted` → "Video #id đã đăng rồi"; có cấu hình FB → đăng, `set_status(posted, fb_post_id)`; lỗi FB →
    giữ `approved`, ghi `error`, thông điệp lỗi; không cấu hình FB → `approved`, thông điệp "Đăng tay: <đường dẫn file>".
  - `reject(store, id) -> str`; `request_redo(store, id) -> str` (trạng thái `redo`, lần chạy sau làm lại câu mở đầu).
- [ ] Test thất bại (respx cho FB): đăng thành công lưu post id + bình luận chứa link; bấm hai lần chỉ 1 request;
  FB 401 → `approved` + error; không cấu hình → thông điệp "Đăng tay"; reject/redo đổi trạng thái; id không tồn tại → "Không tìm thấy".
- [ ] FAIL → code → PASS → Commit `feat: shared approve/reject/redo actions and Facebook Page posting`

---

### Task 3: Telegram bot

**Files:** Create `src/affvid/telegram.py`; Test `tests/test_telegram.py`

**Interfaces:**
- Produces:
  - `class Telegram(token, chat_id, http: httpx.Client | None = None)`: `send_text(text)`, `send_video(row: VideoRow)`
    (gửi file video + caption: KOL, sản phẩm, kiểu mở đầu, chi phí, có ảnh cầm; nút inline
    `✅ Đăng` `approve:<id>`, `❌ Bỏ` `reject:<id>`, `🔄 Làm lại câu mở đầu` `redo:<id>`), `get_updates(offset) -> list[dict]`,
    `answer_callback(callback_id, text)`.
  - `handle_update(update: dict, tg: Telegram, store, settings) -> None`: bỏ qua nếu chat id ≠ `settings.telegram_chat_id`;
    callback → gọi `actions.*`, trả lời bằng `answer_callback` + `send_text`; lệnh `/baocao` → báo cáo ngày (Task 4);
    `/cho` → gửi lại các video `pending`.
  - `notify_new_videos(tg, store)` — gửi mọi video `pending` chưa gửi (cột `notified` trong bảng videos).
- [ ] Test thất bại (respx giả Bot API): sendVideo có đúng 3 nút và callback_data; callback approve gọi actions; chat lạ bị bỏ qua (không request nào); `/cho` gửi lại pending; mỗi video chỉ báo một lần.
- [ ] FAIL → code → PASS → Commit `feat: Telegram bot with inline approve/reject/redo`

---

### Task 4: Báo cáo tối + cảnh báo chi phí + vòng chạy bot

**Files:** Create `src/affvid/reports.py`, `src/affvid/bot.py`; Test `tests/test_reports.py`

**Interfaces:**
- Produces:
  - `daily_report(store, settings, day: date) -> str` — số video đăng trong ngày, lượt xem, bấm link, đơn, hoa hồng
    (từ bảng stats), chi phí tháng / trần, video tốt nhất theo lượt xem.
  - `budget_alerts(store, settings, month: str) -> list[str]` — trả thông điệp cho mốc 80%/100% chưa gửi rồi đánh dấu.
  - `bot.main()` — vòng lặp: long polling `getUpdates` (timeout 30 s) → `handle_update`; mỗi vòng: `notify_new_videos`,
    `budget_alerts`, và gửi `daily_report` một lần sau 21:00 mỗi ngày. Chạy: `uv run python -m affvid.bot`.
    Thiếu `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` → in lỗi dễ hiểu, thoát mã 2.
- [ ] Test thất bại: báo cáo có đủ các dòng và số đúng; cảnh báo 80% gửi một lần, 100% gửi một lần; hàm `due_daily_report(now, last_sent)` đúng sau 21:00.
- [ ] FAIL → code → PASS → Commit `feat: daily report, budget alerts and bot loop`

---

### Task 5: Web duyệt + thống kê

**Files:** Create `src/affvid/web.py`; Test `tests/test_web.py`

**Interfaces:**
- Produces: `create_app(store, settings) -> FastAPI`; chạy `uv run python -m affvid.web` (uvicorn 127.0.0.1:8787).
  - `GET /` hàng chờ: thẻ mỗi video `pending`/`approved` có trình phát video, thông tin, nút Đăng/Bỏ/Làm lại (form POST).
  - `POST /videos/{id}/approve|reject|redo` → gọi `actions.*`, chuyển về `/` kèm thông điệp.
  - `GET /media/{id}` trả file mp4 (chỉ file thuộc video trong DB).
  - `GET /stats`: chi phí tháng / trần (thanh tiến độ), bảng theo KOL, theo kiểu câu mở đầu, theo nền tảng (views, clicks, orders, hoa hồng), form nhập số liệu thủ công `POST /stats`.
  - Middleware kiểm tra Cloudflare Access như Global Constraints. Mọi chuỗi từ DB được `html.escape`.
  Giao diện: HTML + CSS viết tay, chạy tốt trên điện thoại (một cột, nút to), tiếng Việt.
- [ ] Test thất bại (TestClient): `/` liệt kê pending; approve qua web gọi actions; Host = WEB_DOMAIN thiếu header → 403, đúng email → 200, localhost → 200; tên sản phẩm `<script>` bị escape; `/media/999` → 404; nhập số liệu xong `/stats` hiện số.
- [ ] FAIL → code → PASS → Commit `feat: mobile web review queue and stats`

---

### Task 6: Trang link sản phẩm + hướng dẫn Cloudflare

**Files:** Create `src/affvid/linkpage.py`, `docs/setup-cloudflare.md`, `deploy/cloudflared-config.yml.example`; Test `tests/test_linkpage.py`

**Interfaces:**
- Produces: `build_linkpage(store, out_dir: Path) -> Path` — `index.html` liệt kê video `posted` mới nhất trước:
  "Số <id> — <tên sản phẩm>" + nút "Xem trên Shopee" (link affiliate, `rel="nofollow sponsored"`), dòng công bố
  "Trang có link tiếp thị liên kết. Linh và Minh là nhân vật AI.", ô tìm theo số. CLI `uv run python -m affvid.linkpage`.
  `docs/setup-cloudflare.md`: các bước chủ dự án tự làm (chuyển DNS, `cloudflared tunnel login/create/route dns`,
  file config trỏ `WEB_DOMAIN` → `http://127.0.0.1:8787`, tạo Access application cho `WEB_DOMAIN` chỉ cho `WEB_ALLOWED_EMAIL`,
  deploy trang link: `npx wrangler pages deploy output/linkpage --project-name deal-linh-minh`, gắn `LINK_PAGE_DOMAIN`).
- [ ] Test thất bại: chỉ video posted xuất hiện, đúng thứ tự, escape HTML, có dòng công bố, link có `sponsored`.
- [ ] FAIL → code → PASS → Commit `feat: static product link page and Cloudflare setup guide`
