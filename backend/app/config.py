"""Server settings, checked at startup so a misconfigured deployment fails immediately."""

from collections.abc import Mapping
from dataclasses import dataclass

MIN_TOKEN_LENGTH = 16
DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"


class ConfigError(RuntimeError):
    """A required setting is missing or unsafe."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_api_token: str
    allowed_origins: list[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "Settings":
        database_url = env.get("DATABASE_URL", "").strip()
        if not database_url:
            raise ConfigError("DATABASE_URL must be set.")

        token = env.get("ADMIN_API_TOKEN", "").strip()
        if len(token) < MIN_TOKEN_LENGTH or token.startswith("change-me"):
            raise ConfigError(
                f"ADMIN_API_TOKEN must be a private value of at least {MIN_TOKEN_LENGTH} characters. "
                "Generate one with: openssl rand -hex 32"
            )

        origins = env.get("ALLOWED_ORIGINS", "").strip() or DEFAULT_ORIGINS
        return cls(
            database_url=database_url,
            admin_api_token=token,
            allowed_origins=[origin.strip().rstrip("/") for origin in origins.split(",") if origin.strip()],
        )
