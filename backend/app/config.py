from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AIF_", extra="ignore")

    database_url: str = "sqlite:///./aifactory.db"          # Postgres in Docker: postgresql+psycopg://...
    storage_dir: Path = Path("./storage")
    jwt_secret: str = "change-me"
    jwt_minutes: int = 12 * 60
    admin_email: str = "admin@aifactory.local"
    admin_password: str = "ChangeMe!123"
    allow_self_registration: bool = True
    max_upload_mb: int = 2048
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    mlflow_tracking_uri: str = ""                             # e.g. http://mlflow:5000
    worker_poll_seconds: float = 2.0


settings = Settings()
