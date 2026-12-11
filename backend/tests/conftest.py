"""Общие настройки тестов.

Тесты НЕ трогают рабочую базу: используется отдельная БД <имя>_test на том же
сервере PostgreSQL (создаётся автоматически).
  - tests/users    — модуль Участника №1, работает на SQLite в памяти;
  - tests/booking  — модуль Участника №2, нужен PostgreSQL (EXCLUDE, FOR UPDATE);
  - test_infrastructure.py — Участник №3, проверяет поднятую систему через Nginx.
Запуск в Docker:  docker compose run --rm migrate python -m pytest -v
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_base = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://campus:campus_pass@localhost:15432/campus_booking"
)
_server, _db = _base.rsplit("/", 1)
_db = _db.split("?")[0]
TEST_DB = _db if _db.endswith("_test") else f"{_db}_test"
os.environ["DATABASE_URL"] = f"{_server}/{TEST_DB}"
os.environ.pop("DATABASE_READ_URL", None)
os.environ["SECRET_KEY"] = "test-secret-key"

POSTGRES_AVAILABLE = False
try:
    import psycopg

    with psycopg.connect(
        f"{_server.replace('postgresql+psycopg://', 'postgresql://')}/postgres",
        autocommit=True,
        connect_timeout=3,
    ) as _conn:
        if not _conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,)).fetchone():
            _conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    POSTGRES_AVAILABLE = True
except Exception as _e:  # noqa: BLE001
    print(f"[tests] PostgreSQL недоступен ({_e}); тесты модуля Booking будут пропущены")
