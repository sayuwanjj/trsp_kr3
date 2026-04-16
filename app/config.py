from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Mode(str, Enum):
    DEV = "DEV"
    PROD = "PROD"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    mode: Mode = Mode.DEV
    docs_user: str = "docs"
    docs_password: str = "docs123"
    jwt_secret: str = "change-me-in-production-very-secret-key-12345"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/fastapi_todos"
    )

    @field_validator("mode", mode="before")
    @classmethod
    def normalize_mode(cls, value: object) -> object:
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("docs_user", "docs_password")
    @classmethod
    def docs_credentials_must_not_be_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Docs credentials must not be empty")
        return value.strip()

    @field_validator("database_url")
    @classmethod
    def database_url_must_not_be_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("DATABASE_URL must not be empty")
        return value.strip()


@lru_cache
def get_settings() -> Settings:
    return Settings()
