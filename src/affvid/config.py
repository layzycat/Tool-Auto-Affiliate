"""Cấu hình đọc từ .env."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore",
                                      env_ignore_empty=True)

    # Nhà cung cấp cho việc viết kịch bản và chọn KOL: "claude" hoặc "gemini"
    llm_provider: str = "claude"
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


def load_settings() -> Settings:
    return Settings()
