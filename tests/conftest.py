import pytest

from app import database


@pytest.fixture(scope="session", autouse=True)
def db():
    database.init_db()
    yield
    database.close_db()


@pytest.fixture(autouse=True)
def clean_tables(db):
    """Каждый тест начинается с пустых таблиц -> тесты изолированы."""
    with database.pool.connection() as c:
        c.execute("TRUNCATE bookings, idempotency_keys, audit_logs RESTART IDENTITY")
    yield
