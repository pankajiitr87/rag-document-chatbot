from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    supabase_url: str
    supabase_service_key: str
    supabase_bucket: str = "documents"

    gemini_api_key: str
    gemini_chat_model: str = "gemini-3.5-flash"
    gemini_embed_model: str = "gemini-embedding-001"
    embed_dim: int = 768  # must match vector(768) in schema.sql

    allowed_origins: str = "http://localhost:3000"
    max_file_mb: int = 10
    max_pages: int = 200
    chunk_size: int = 1200
    chunk_overlap: int = 200
    top_k: int = 6
    min_similarity: float = 0.5


@lru_cache
def get_settings() -> Settings:
    return Settings()
