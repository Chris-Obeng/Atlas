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
    # Credential for the OpenAI-compatible gateway (seekai.cc) used by
    # ChatOpenAI. Deliberately NOT named OPENAI_API_KEY: a real OpenAI key
    # exported in the shell/OS environment takes precedence over `.env` in
    # pydantic-settings, so a stray OPENAI_API_KEY silently replaced the
    # gateway key and every model call failed with 401 "Invalid token".
    model_api_key: str
    model_base_url: str = "https://seekai.cc/v1"
    tavily_api_key: str
    e2b_api_key: str
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    clerk_secret_key: str = ""
    clerk_jwt_key: str = ""
    clerk_authorized_parties: CommaSeparatedStrings = ["http://localhost:3000"]
    cors_origins: CommaSeparatedStrings = ["http://localhost:3000"]
    # Server-only shared secret for the Clerk webhook user-sync endpoint.
    internal_api_secret: str = ""

    # --- Voice (Deepgram speech-to-speech agent) ---
    deepgram_api_key: str = ""
    # Public base URL of THIS API as reachable by Deepgram's servers, e.g.
    # "https://atlas-backend.onrender.com". localhost only works through a
    # tunnel — Deepgram calls the think endpoint server-to-server.
    public_api_url: str = "http://localhost:8000"
    # HMAC key for voice session tokens. Falls back to INTERNAL_API_SECRET.
    voice_token_secret: str = ""
    voice_token_ttl_seconds: int = 3600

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
