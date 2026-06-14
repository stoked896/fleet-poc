from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from the environment / .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://fleet:fleet@localhost:5432/fleet"
    cors_origins: list[str] = ["http://localhost:3000"]
    api_title: str = "Fleet API"
    api_version: str = "0.1.0"


settings = Settings()
