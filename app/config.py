"""Настройки. Всё берётся из переменных окружения (docker-compose их задаёт)."""
import os

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/campus"
)
