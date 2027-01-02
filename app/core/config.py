from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str
    redis_url: str
    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    openai_api_key: str
    openai_extraction_model: str = "gpt-4o-mini"
    openai_risk_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    # Sampling temperature for the extraction and Q&A chat calls. None means
    # "don't send it" (the OpenAI default), which keeps production behaviour
    # unchanged; the eval harness sets 0 so runs are comparable.
    openai_temperature: float | None = None
    # RAG retrieval knobs — overridable so the eval sweep can try alternatives.
    chunk_tokens: int = 300
    chunk_overlap_tokens: int = 50
    retrieval_top_k: int = 5
    # Size limits, in characters (about 900 per minute of talk).
    # Questions about one meeting get its whole transcript up to this size.
    whole_transcript_max_chars: int = 90_000
    # Above it they get this many of the closest excerpts instead.
    long_meeting_top_k: int = 15
    # Decisions and tasks are read out of a transcript in parts of this size.
    # Given more, the model returns a list of about the same length and drops the rest.
    extraction_part_chars: int = 12_000
    # Longer uploads are refused, to bound the time and cost of processing one.
    transcript_max_chars: int = 400_000
    rate_limit_enabled: bool = True
    cors_origins: str = "http://localhost:3000"

    class Config:
        env_file = ".env"
        extra = "ignore"

    @property
    def cors_origins_list(self) -> list[str]:
        """CORS_ORIGINS is a comma-separated string in .env (e.g. for adding a
        prod frontend origin alongside the local dev one) — parsed here so
        main.py doesn't have to."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
