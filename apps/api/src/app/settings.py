from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from the environment / .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://fleet:fleet@localhost:5432/fleet"
    redis_url: str = "redis://localhost:6379"
    cors_origins: list[str] = ["http://localhost:3000"]
    api_title: str = "Fleet API"
    api_version: str = "0.1.0"

    # Anomaly-detection thresholds (see telemetry.processing).
    max_speed_mps: float = 8.0
    max_battery_drop_pct_per_s: float = 2.0
    min_battery_pct: int = 15


settings = Settings()
