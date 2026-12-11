import socket

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    # Запись — всегда в primary
    database_url: str = "postgresql+psycopg://campus:campus_pass@localhost:5432/campus_booking"
    # Чтение — из реплики (если не задано, читаем из primary)
    database_read_url: str | None = None
    redis_url: str = "redis://localhost:6379/0"

    instance_id: str = socket.gethostname()


settings = Settings()
