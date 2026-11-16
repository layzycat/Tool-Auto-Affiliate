# Đưa web duyệt và trang link lên tên miền (Cloudflare, miễn phí)

Bạn tự làm các bước dưới (cần đăng nhập tài khoản của bạn). Điền trước trong `.env`:
`WEB_DOMAIN` (ví dụ `app.tenmien.vn`), `LINK_PAGE_DOMAIN` (ví dụ `deal.tenmien.vn`), `WEB_ALLOWED_EMAIL`.

## 1. Chuyển DNS tên miền sang Cloudflare
1. Tạo tài khoản tại dash.cloudflare.com → **Add a domain** → nhập tên miền → gói **Free**.
2. Cloudflare cho 2 nameserver. Vào trang quản lý tên miền ở nhà đăng ký hiện tại, thay nameserver bằng 2 cái đó.
3. Chờ Cloudflare báo **Active** (vài phút đến vài giờ).

## 2. Bật đăng nhập trước (Cloudflare Access) — làm TRƯỚC khi mở tunnel
1. Cloudflare dashboard → **Zero Trust** → **Access** → **Applications** → **Add an application** → **Self-hosted**.
2. Domain: `app.tenmien.vn`. Policy: **Allow**, Include → **Emails** → email trong `WEB_ALLOWED_EMAIL`.
3. Mở application vừa tạo → **Overview** → chép **Application Audience (AUD) Tag** vào `CF_ACCESS_AUD` trong `.env`.
4. Zero Trust → **Settings** → **Custom pages**/**General**: chép tên team (dạng `ten.cloudflareaccess.com`) vào `CF_ACCESS_TEAM_DOMAIN`.
5. Thiếu 2 giá trị này, web **từ chối mọi truy cập qua tên miền** (vẫn dùng được trên máy ở `http://127.0.0.1:8787`).
   Tool kiểm tra chữ ký của Cloudflare, không chỉ tin header email.



## 3. Mở web duyệt ra tên miền (Cloudflare Tunnel)
```bash
brew install cloudflared
cloudflared tunnel login
cloudflared tunnel create affvid
cloudflared tunnel route dns affvid app.tenmien.vn
```
Chép `deploy/cloudflared-config.yml.example` thành `~/.cloudflared/config.yml`, điền ID tunnel (in ra ở lệnh `create`).
Chạy web và tunnel (mỗi lệnh một cửa sổ Terminal):
```bash
uv run python -m affvid.web
cloudflared tunnel run affvid
```

## 4. Trang link sản phẩm (Cloudflare Pages)
```bash
uv run python -m affvid.linkpage
npx wrangler pages deploy output/linkpage --project-name deal-linh-minh
```
Lần đầu: Cloudflare dashboard → **Workers & Pages** → project `deal-linh-minh` → **Custom domains** → thêm `deal.tenmien.vn`.
Chạy lại 2 lệnh trên mỗi khi có video mới được đăng. Trang này mở được cả khi máy tắt.

## 5. Telegram bot
```bash
uv run python -m affvid.bot
```
Nhắn `/start` cho bot. Lệnh: `/cho` (video chờ duyệt), `/baocao` (báo cáo hôm nay). Báo cáo tự gửi lúc 21:00.
