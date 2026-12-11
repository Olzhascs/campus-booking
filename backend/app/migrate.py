"""
Одноразовая подготовка БД (сервис `migrate` в docker-compose).
Запускается ДО старта backend1..3, чтобы экземпляры не создавали таблицы одновременно.

Порядок важен:
  1. Модуль Users (Участник №1): таблицы roles, users, resource_types, resources
     (SQLAlchemy create_all) + демо-данные (роли, админ, аудитории).
  2. Модуль Booking (Участник №2): SQL-миграции bookings, idempotency_keys, audit_logs.
     bookings.room_id ссылается на resources(id), поэтому идёт вторым.
"""
import logging
import sys
import time

from sqlalchemy import text

from app.core.db import Base, write_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s migrate: %(message)s")
log = logging.getLogger("migrate")


def wait_for_db(retries: int = 30) -> None:
    for i in range(retries):
        try:
            with write_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception:  # noqa: BLE001
            log.info("Жду БД... (%s/%s)", i + 1, retries)
            time.sleep(1)
    log.error("БД недоступна")
    sys.exit(1)


def main() -> None:
    wait_for_db()

    # 1. Users & Resources
    import app.modules.users.models  # noqa: F401  — регистрирует модели в Base.metadata
    from app.modules.users import seed

    Base.metadata.create_all(write_engine)
    log.info("Таблицы модуля Users: %s", ", ".join(sorted(Base.metadata.tables)))
    seed.main()

    # 2. Booking
    from app.modules.booking import database as booking_db

    booking_db.open_pool(wait=True)
    try:
        booking_db.run_migrations()
    finally:
        booking_db.close_pool()
    log.info("Таблицы модуля Booking: bookings, idempotency_keys, audit_logs")
    log.info("Миграции завершены")


if __name__ == "__main__":
    main()
