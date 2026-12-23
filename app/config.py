"""All settings live here. Values come from environment variables or the .env file."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # The AI model. Groq is used if its key is set, then Claude. With no key, demo mode.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    max_tokens: int = 32000

    # Storage. SQLite by default; use postgresql://user:pass@host/db for PostgreSQL.
    data_dir: Path = ROOT / "data"
    database_url: str = ""

    # Running generated code. "docker" is isolated. "local" is NOT isolated.
    sandbox: str = "docker"
    sandbox_image: str = "ai-team-sandbox"
    test_timeout: int = 120

    # How many times the team may loop before asking a human.
    max_review_rounds: int = 2
    max_fix_rounds: int = 3

    logfire_token: str = ""  # optional monitoring

    demo_delay: float = 1.5  # seconds each scripted agent "thinks" in demo mode

    @property
    def provider(self) -> str:
        return "groq" if self.groq_api_key else "claude" if self.anthropic_api_key else "demo"

    @property
    def model(self) -> str:
        return self.groq_model if self.provider == "groq" else self.claude_model

    @property
    def demo_mode(self) -> bool:
        return self.provider == "demo"

    @property
    def db_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'platform.db').as_posix()}"

    @property
    def is_postgres(self) -> bool:
        return self.db_url.startswith("postgres")


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
