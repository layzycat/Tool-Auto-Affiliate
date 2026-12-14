"""Cấu hình đọc từ .env."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      env_ignore_empty=True)

    # Nhà cung cấp cho việc viết kịch bản và chọn KOL: "claude" hoặc "gemini"
    llm_provider: str = "claude"
    # FREE_ONLY=true: chặn mọi dịch vụ trả phí (Claude, FPT, ElevenLabs, fal, HeyGen).
    # Chỉ còn Gemini (khóa gói miễn phí), giọng Korva và avatar ảnh tĩnh "still".
    free_only: bool = False
    # Tạo ảnh mặt KOL: "fal" (trả phí) hoặc "local" (Z-Image Turbo qua mflux, chạy trên máy, 0 đ).
    # FREE_ONLY=true luôn dùng "local".
    face_provider: str = "fal"
    mflux_tool: str = "mflux-generate-z-image-turbo"
    mflux_hf_home: Path = Path("models/hf")
    # Bản đã lượng tử hóa 8-bit (tạo bằng mflux-save). Có thì nạp nhanh, không thì lượng tử hóa mỗi lần (rất chậm, tốn RAM).
    mflux_model_path: Path = Path("models/z-image-turbo-q8")
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    fpt_api_key: str | None = None
    elevenlabs_api_key: str | None = None
    # Giọng mặc định là giọng mẫu; nên chọn một giọng tiếng Việt trong Voice Library.
    elevenlabs_voice_id: str = "21m00Tcm4TlvDq8ikWAM"
    fal_api_key: str | None = None
    heygen_api_key: str | None = None
    # Telegram bot (giai đoạn 2): token từ @BotFather, chat ID của chủ dự án
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    # Web theo dõi trên tên miền (giai đoạn 2): Cloudflare Tunnel + Access, trang link trên Cloudflare Pages
    web_domain: str | None = None
    link_page_domain: str | None = None
    web_allowed_email: str | None = None
    cloudflare_api_token: str | None = None
    cloudflare_account_id: str | None = None
    # Cloudflare Access: tên team (vd "ten.cloudflareaccess.com") và Application Audience (AUD) tag để kiểm tra chữ ký
    cf_access_team_domain: str | None = None
    cf_access_aud: str | None = None
    usd_to_vnd: float = 26000
    monthly_budget_vnd: int = 1_000_000
    output_dir: Path = Path("output")
    db_path: Path = Path("data/affvid.db")
    # Facebook Page (đăng tự động khi bấm Đăng)
    fb_page_id: str | None = None
    fb_page_token: str | None = None
    # Shopee Affiliate Open API (GraphQL): App ID + Secret lấy trong portal affiliate,
    # mục "Mở API". Chưa có quyền thì để trống — client báo lỗi rõ ràng thay vì gọi API.
    shopee_app_id: str | None = None
    shopee_secret: str | None = None
    shopee_endpoint: str = "https://open-api.affiliate.shopee.vn/graphql"
    # Addlivetag Data API (WIN Finder): key tạo tại addlivetag.com → API Key.
    # Nguồn dữ liệu sản phẩm thay Shopee Open API (Shopee đã từ chối mở quyền
    # 2026-12-11). Chưa có key thì để trống — WIN Finder báo lỗi rõ ràng.
    addlivetag_api_key: str | None = None
    # Affiliate ID Shopee của Hà (dãy số trong portal, không phải mật khẩu):
    # WIN Finder dùng để dựng link affiliate tự động qua addlivetag (affLink).
    # Để trống thì WIN Finder chỉ tìm sản phẩm, link vẫn tạo tay.
    shopee_affiliate_id: str | None = None


def load_settings() -> Settings:
    return Settings()
