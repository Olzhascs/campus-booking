"""
Подключение к PostgreSQL: разделение чтения и записи.

    get_db()       — сессия к PRIMARY. Используйте для всего, что пишет в БД
                     (регистрация, создание/отмена бронирования и т.д.),
                     а также для чтений, где нужна строгая согласованность
                     (проверка доступности аудитории перед бронированием!).
    get_read_db()  — сессия к REPLICA. Для "тяжёлых" чтений, где допустимо
                     небольшое отставание: список аудиторий, история бронирований.
                     Если реплика недоступна — автоматически используется primary.

Пример в роутере:
    from app.core.db import get_db, get_read_db

    @router.get("/resources")
    def list_resources(db: Session = Depends(get_read_db)): ...

    @router.post("/bookings")
    def create_booking(db: Session = Depends(get_db)): ...
"""
import logging
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Общий Base для моделей всех модулей (users, resources, bookings...)."""


def _engine_kwargs(url: str) -> dict:
    if url.startswith("sqlite"):  # unit-тесты модуля Users работают на SQLite в памяти
        return {}
    return dict(
        pool_pre_ping=True,   # проверяет соединение перед использованием (переживает рестарт БД)
        pool_size=5,
        max_overflow=10,
        pool_recycle=1800,
    )


write_engine = create_engine(settings.database_url, **_engine_kwargs(settings.database_url))
read_engine = (
    create_engine(
        settings.database_read_url,
        connect_args={"connect_timeout": 2},
        **_engine_kwargs(settings.database_read_url),
    )
    if settings.database_read_url
    else write_engine
)

WriteSession = sessionmaker(bind=write_engine, autoflush=False, expire_on_commit=False)
ReadSession = sessionmaker(bind=read_engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = WriteSession()
    try:
        yield db
    finally:
        db.close()


def _replica_alive() -> bool:
    if read_engine is write_engine:
        return False
    try:
        with read_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except OperationalError:
        log.warning("Реплика недоступна — чтение переключено на primary")
        return False


def get_read_db() -> Generator[Session, None, None]:
    db = ReadSession() if _replica_alive() else WriteSession()
    try:
        yield db
    finally:
        db.close()
