import secrets
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROCESS_SECRET = secrets.token_hex(32)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    access_password: str = ""
    session_ttl_minutes: int = 60
    max_upload_mb: int = 20
    temp_root: str = "/tmp/quote_sessions"
    templates_dir: str = "/app/templates"
    frontend_dist_dir: str = "/app/frontend_dist"
    mock_ai: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    cookie_secret: str = ""

    @property
    def effective_cookie_secret(self) -> str:
        return self.cookie_secret or _PROCESS_SECRET

    def resolve_templates_dir(self) -> Path:
        configured = Path(self.templates_dir)
        if self.templates_dir != "/app/templates" or configured.exists() or Path("/app").is_dir():
            return configured
        return Path(__file__).resolve().parents[2] / "templates"

    def resolve_frontend_dist_dir(self) -> Path | None:
        for candidate in (
            Path(self.frontend_dist_dir),
            Path(__file__).resolve().parents[2] / "frontend" / "dist",
        ):
            if candidate.is_dir() and (candidate / "index.html").is_file():
                return candidate
        return None


def get_settings() -> Settings:
    return Settings()
