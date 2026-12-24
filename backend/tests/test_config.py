import pytest

from app.config import ConfigError, Settings

VALID = {"DATABASE_URL": "postgresql://x", "ADMIN_API_TOKEN": "a-long-random-admin-token"}


def test_valid_settings():
    settings = Settings.from_env(VALID)
    assert settings.database_url == "postgresql://x"
    assert settings.allowed_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_origins_are_split_and_trimmed():
    env = {**VALID, "ALLOWED_ORIGINS": "https://a.com, https://b.com/"}
    assert Settings.from_env(env).allowed_origins == ["https://a.com", "https://b.com"]


@pytest.mark.parametrize("token", ["", "admin", "short", "change-me-to-a-long-random-string"])
def test_missing_or_guessable_admin_token_stops_startup(token):
    with pytest.raises(ConfigError, match="ADMIN_API_TOKEN"):
        Settings.from_env({**VALID, "ADMIN_API_TOKEN": token})


def test_missing_database_url_stops_startup():
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        Settings.from_env({"ADMIN_API_TOKEN": VALID["ADMIN_API_TOKEN"]})
