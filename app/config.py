from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    mssql_host: str = "localhost"
    mssql_port: int = 1433
    mssql_database: str = "Aqg"
    mssql_user: str = "sa"
    mssql_sa_password: str
    mssql_driver: str = "ODBC Driver 18 for SQL Server"

    auto_migrate: bool = True

    tokenizer_name: str = "Qwen/Qwen3-Embedding-0.6B"
    chunk_max_tokens: int = 600
    chunk_overlap_tokens: int = 90

    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_batch_size: int = 16
    min_topic_similarity: float = 0.40

    generation_model: str = "qwen3:8b"
    generation_temperature: float = 0.4
    generation_context_tokens: int = 8192
    generation_max_tokens: int = 3000  # stops runaway answers
    generation_attempts: int = 3

    # Rewritten after every review decision; quotes the book, so it is kept out of git.
    review_file: Path = PROJECT_ROOT / "reports" / "reviewed" / "reviewed_questions.txt"

    # The review website on Vercel (review_site/), read by `python -m app.review_site pull`.
    review_site_url: str | None = None

    def database_url(self, database: str | None = None) -> URL:
        return URL.create(
            "mssql+pyodbc",
            username=self.mssql_user,
            password=self.mssql_sa_password,
            host=self.mssql_host,
            port=self.mssql_port,
            database=database or self.mssql_database,
            query={"driver": self.mssql_driver, "Encrypt": "yes", "TrustServerCertificate": "yes"},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
