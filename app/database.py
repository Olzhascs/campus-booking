"""Подключение к PostgreSQL + запуск миграций при старте.

pool.connection() = ОДНА ТРАНЗАКЦИЯ:
  - вышли из блока `with` нормально  -> COMMIT
  - вылетело исключение              -> ROLLBACK
"""
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import DATABASE_URL

pool = ConnectionPool(
    DATABASE_URL,
    min_size=1,
    max_size=20,
    kwargs={"row_factory": dict_row},  # строки приходят как dict
    open=False,
)

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def run_migrations() -> None:
    """Выполняет все .sql по порядку. advisory lock — чтобы несколько реплик
    не мигрировали одновременно."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424242)")
        for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))


def init_db() -> None:
    pool.open(wait=True, timeout=30)
    run_migrations()


def close_db() -> None:
    pool.close()
