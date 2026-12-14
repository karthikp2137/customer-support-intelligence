from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEV_SECRET_KEY = "dev-only-change-me-in-production-0123456789abcdef"


def _is_placeholder(value: str) -> bool:
    """Template values from the .env.example files."""
    return any(marker in value.lower() for marker in ("change-me", "replace-with"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "development" allows the built-in dev defaults; anything else (e.g. "production") requires real secrets.
    environment: str = "development"
    database_url: str = "postgresql+psycopg://csi:csi_dev_pw@localhost:5432/csi"
    # Alternative to DATABASE_URL: separate parts, assembled with proper escaping, so a password may contain
    # URL-special characters such as @ : / % # ?. Docker Compose uses these. Set one style, not both.
    db_host: str | None = None
    db_port: int = 5432
    db_user: str | None = None
    db_password: str | None = None
    db_name: str | None = None
    secret_key: str = DEV_SECRET_KEY
    access_token_expire_minutes: int = 60 * 8
    jwt_algorithm: str = "HS256"
    # JSON list in the environment, e.g. CORS_ORIGINS='["https://support.example.com"]'.
    # Not needed when the frontend and API share an origin (the Docker setup proxies /api through nginx).
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    ml_artifacts_dir: str = str(BACKEND_DIR / "artifacts")

    @model_validator(mode="after")
    def _database_url_from_parts(self) -> "Settings":
        parts = {"DB_HOST": self.db_host, "DB_USER": self.db_user, "DB_PASSWORD": self.db_password,
                 "DB_NAME": self.db_name}
        if not any(parts.values()):
            return self
        if "database_url" in self.model_fields_set:
            raise ValueError("Set either DATABASE_URL or the DB_* variables, not both")
        missing = [name for name, value in parts.items() if not value]
        if missing:
            raise ValueError(f"Missing database settings: {', '.join(missing)}")
        self.database_url = URL.create(
            "postgresql+psycopg", username=self.db_user, password=self.db_password,
            host=self.db_host, port=self.db_port, database=self.db_name,
        ).render_as_string(hide_password=False)  # percent-encodes special characters
        return self

    @model_validator(mode="after")
    def _require_real_secrets_outside_development(self) -> "Settings":
        if self.environment != "development":
            if self.secret_key == DEV_SECRET_KEY or len(self.secret_key) < 32 or _is_placeholder(self.secret_key):
                raise ValueError("SECRET_KEY must be set to a random value of at least 32 characters "
                                 "when ENVIRONMENT is not 'development'")
            if self.jwt_algorithm != "HS256":
                raise ValueError("Only HS256 is supported")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
