"""Environment-driven backend settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dropwise.db"
    redis_url: str = "redis://localhost:6379/0"
    osrm_url: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"


settings = Settings()
