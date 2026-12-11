"""Тесты модуля Booking (Участник №2): нужен настоящий PostgreSQL
(EXCLUDE-констрейнт, SELECT ... FOR UPDATE, параллельные транзакции)."""
import pytest

from tests.conftest import POSTGRES_AVAILABLE

if not POSTGRES_AVAILABLE:
    pytest.skip("PostgreSQL недоступен", allow_module_level=True)

from app.core.db import Base, write_engine  # noqa: E402
from app.modules.booking import database  # noqa: E402
import app.modules.users.models  # noqa: E402,F401
from app.modules.users import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def db():
    # та же последовательность, что у сервиса migrate:
    # таблицы и демо-данные модуля Users -> миграции модуля Booking
    Base.metadata.create_all(write_engine)
    seed.main()
    database.init_db()
    yield
    database.close_db()


@pytest.fixture(autouse=True)
def clean_tables(db):
    """Каждый тест начинается с пустых таблиц бронирования -> тесты изолированы."""
    with database.pool.connection() as c:
        c.execute("TRUNCATE bookings, idempotency_keys, audit_logs RESTART IDENTITY")
        c.execute("UPDATE resources SET is_active = true")
    yield
