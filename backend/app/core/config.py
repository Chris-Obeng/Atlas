import os
from functools import lru_cache
from typing import Annotated, Any

from dotenv import load_dotenv
from pydantic import BeforeValidator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

load_dotenv()


def _split_comma_separated(value: Any) -> Any:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


CommaSeparatedStrings = Annotated[
    list[str], NoDecode, BeforeValidator(_split_comma_separated)
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )
    
    database_url: str
    model_name: str
    tavily_api_key: str
    e2b_api_key: str
    groq_api_key: str
    clerk_secret_key: str = ""
    clerk_jwt_key: str = ""
    clerk_authorized_parties: CommaSeparatedStrings = ["http://localhost:3000"]
    cors_origins: CommaSeparatedStrings = ["http://localhost:3000"]
    # Server-only shared secret for the Clerk webhook user-sync endpoint.
    internal_api_secret: str = ""

    @property
    def sqlalchemy_url(self) -> str:
        """Return a SQLAlchemy URL using psycopg v3."""
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        return self.database_url

    @property
    def postgres_dsn(self) -> str:
        """Return a psycopg-compatible PostgreSQL DSN."""
        if self.database_url.startswith("postgresql+psycopg://"):
            return self.database_url.replace(
                "postgresql+psycopg://", "postgresql://", 1
            )
        return self.database_url

    @property
    def postgres_url(self) -> str:
        """Backward-compatible alias for the SQLAlchemy URL."""
        return self.sqlalchemy_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
