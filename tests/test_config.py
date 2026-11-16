from pathlib import Path

from affvid.config import Settings

ROOT = Path(__file__).resolve().parents[1]


def test_env_example_copied_as_is_keeps_default_voice_id():
    s = Settings(_env_file=ROOT / ".env.example")
    assert s.elevenlabs_voice_id


def test_telegram_and_web_settings_load_from_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text("TELEGRAM_BOT_TOKEN=123:abc\nTELEGRAM_CHAT_ID=987\nWEB_DOMAIN=app.example.vn\n"
                   "LINK_PAGE_DOMAIN=deal.example.vn\nWEB_ALLOWED_EMAIL=me@example.vn\n"
                   "CLOUDFLARE_API_TOKEN=cf\nCLOUDFLARE_ACCOUNT_ID=acc\n", encoding="utf-8")
    s = Settings(_env_file=env)
    assert (s.telegram_bot_token, s.telegram_chat_id) == ("123:abc", "987")
    assert (s.web_domain, s.link_page_domain, s.web_allowed_email) == ("app.example.vn", "deal.example.vn", "me@example.vn")
    assert (s.cloudflare_api_token, s.cloudflare_account_id) == ("cf", "acc")


def test_telegram_and_web_settings_default_to_none():
    s = Settings(_env_file=None)
    assert s.telegram_bot_token is None and s.web_domain is None
