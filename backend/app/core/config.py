"""Application settings loaded from environment variables and ``.env``."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py is located at backend/app/core/config.py, so parents[2] is backend/.
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration for the NexaOps backend."""

    DATABASE_URL: str
    SECRET_KEY: str | None = None
    OPENAI_API_KEY: str | None = None

    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    JWT_ISSUER: str = "nexaops"
    JWT_AUDIENCE: str = "nexaops-api"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
