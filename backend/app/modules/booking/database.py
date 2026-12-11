"""Подключение модуля Booking к PostgreSQL (psycopg 3, чистый SQL).

pool.connection() = ОДНА ТРАНЗАКЦИЯ:
  - вышли из блока `with` нормально  -> COMMIT
  - вылетело исключение              -> ROLLBACK

Адрес БД общий для всей системы (DATABASE_URL -> PostgreSQL primary).
Миграции выполняет сервис `migrate` один раз до старта backend1..3.
"""
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import settings

# SQLAlchemy-адрес "postgresql+psycopg://..." -> обычный адрес libpq "postgresql://..."
DATABASE_URL = settings.database_url.replace("postgresql+psycopg://", "postgresql://")

def _new_pool() -> ConnectionPool:
    return ConnectionPool(
        DATABASE_URL,
        min_size=1,
        max_size=5,   # 3 контейнера x 2 воркера x 5 = 30 соединений максимум
        kwargs={"row_factory": dict_row},  # строки приходят как dict
        open=False,
    )


# Используйте как database.pool (атрибут модуля): закрытый пул psycopg
# нельзя открыть повторно, поэтому open_pool() при необходимости создаёт новый.
pool = _new_pool()
_used = False


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def is_postgres() -> bool:
    return DATABASE_URL.startswith("postgresql://")


def run_migrations() -> None:
    """Выполняет все .sql по порядку. advisory lock — чтобы несколько экземпляров
    не мигрировали одновременно."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424242)")
        for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))


def open_pool(wait: bool = False) -> bool:
    """Открывает пул. Возвращает True, если открыл именно этот вызов."""
    global pool, _used
    if not is_postgres() or not pool.closed:
        return False
    if _used:  # этот пул уже открывали и закрыли — нужен новый
        pool = _new_pool()
    pool.open(wait=wait, timeout=30)
    _used = True
    return True


def close_pool() -> None:
    if not pool.closed:
        pool.close()


def init_db() -> None:
    """Для тестов модуля: открыть пул и применить миграции."""
    open_pool(wait=True)
    run_migrations()


def close_db() -> None:
    close_pool()
