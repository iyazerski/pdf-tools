from pathlib import Path
from typing import Literal

from pydantic import Field, NonNegativeInt, PositiveInt, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    app_username: str = Field(min_length=1)
    app_password: SecretStr = Field(min_length=1)
    session_secret: SecretStr = Field(min_length=1)
    bind_addr: str = "0.0.0.0:8091"
    external_process_timeout_secs: PositiveInt = 120
    max_pdf_jobs: PositiveInt = 2
    upload_cache_ttl_secs: NonNegativeInt = 1200
    cookie_secure: bool | Literal["auto"] = "auto"
    trust_proxy_headers: bool = False
    log_level: Literal["debug", "info", "warn", "error"] = "info"

    @field_validator("log_level", "cookie_secure", mode="before")
    @classmethod
    def normalize(cls, value: object) -> object:
        """Accept mixed case and surrounding whitespace in log level and cookie settings."""
        return value.strip().lower() if isinstance(value, str) else value
