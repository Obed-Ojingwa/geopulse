"""All settings come from environment variables (or a local .env file)."""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://geopulse:geopulse@localhost:5433/geopulse"

    supabase_url: str = ""
    supabase_jwt_secret: str = ""  # only for projects on legacy HS256 tokens
    # Local development only: enables POST /auth/dev-login so the stack runs without Supabase.
    dev_login: bool = False

    allowed_origins: str = "http://localhost:5173"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    max_aoi_km2: float = 25
    max_scenes_per_job: int = 40
    max_span_days: int = 731  # two years, allowing for a leap day
    log_level: str = "INFO"
    run_worker: bool = True  # tests switch the background worker off

    @property
    def origins(self) -> list[str]:
        origins = []
        for value in self.allowed_origins.split(","):
            origin = value.strip().rstrip("/")
            if origin:
                origins.append(origin)
        return origins

    @property
    def sqlalchemy_url(self) -> str:
        """Supabase and Render hand out postgres:// URLs; SQLAlchemy needs the driver named."""
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @model_validator(mode="after")
    def dev_login_is_local_only(self):
        # The dev login needs no password, so it must never exist next to a real auth project.
        if self.dev_login and self.supabase_url:
            raise ValueError("DEV_LOGIN must be off when SUPABASE_URL is set")
        if self.dev_login and len(self.supabase_jwt_secret) < 32:
            raise ValueError("DEV_LOGIN needs SUPABASE_JWT_SECRET (32+ characters) to sign local tokens")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
