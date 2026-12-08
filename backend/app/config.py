from functools import lru_cache
import json
from json import JSONDecodeError
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Interview Ready AI"
    app_env: str = "local"
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    anthropic_api_key: str = ""
    # Used for the final report and for revising answers.
    claude_model: str = "claude-opus-5-5"
    # The analysis uses faster models: one for writing questions and drafting answers,
    # and a smaller one for pulling facts out of the job posting, resume and company text.
    claude_drafting_model: str = "claude-sonnet-5-5"
    claude_extraction_model: str = "claude-haiku-5-5"

    # The owner password. Signing in with it is optional and gives unlimited use; everyone else uses
    # the app as a guest, within the daily limits below. Left empty, nobody can sign in.
    app_password: str = ""
    # Signs the session cookie given out after signing in. Left empty, a random secret is made at
    # startup, so everyone has to sign in again after each restart or deploy.
    session_secret: str = ""

    # What one guest IP address may do in a rolling 24 hours. Each analysis makes many Claude calls;
    # revisions covers answer revisions and final reports, one Claude call each. Only successful
    # uses count. 0 means guests cannot do it at all, so the password is needed.
    guest_daily_analyses: int = 3
    guest_daily_revisions: int = 30
    # Where guests' recent uses are saved, so a restart does not reset the daily limits.
    usage_store_path: str = "./usage.json"

    chroma_persist_dir: str = "./chroma_db"
    session_store_path: str = "./sessions"
    allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]

        value = value.strip()
        if not value:
            return []

        if value.startswith("["):
            try:
                decoded = json.loads(value)
            except JSONDecodeError:
                decoded = None
            if isinstance(decoded, list):
                return [str(origin).strip() for origin in decoded if str(origin).strip()]

        return [origin.strip() for origin in value.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
