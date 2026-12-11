"""БИЗНЕС-ЛОГИКА + SQL. Весь модуль держится на 3 идеях:

 1. Двойная бронь невозможна: EXCLUDE-констрейнт в БД (см. 001_init.sql).
 2. Каждая операция = одна транзакция (with pool.connection()).
 3. Повтор запроса безопасен: таблица idempotency_keys.
"""
import hashlib
import json

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from psycopg.errors import ExclusionViolation, ForeignKeyViolation
from psycopg.types.json import Jsonb

from app.modules.booking import database


def request_hash(data) -> str:
    body = json.dumps(data.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def _audit(conn, user_id, action, booking_id, details=None):
    conn.execute(
        "INSERT INTO audit_logs (user_id, action, booking_id, details) "
        "VALUES (%s, %s, %s, %s)",
        (user_id, action, booking_id, Jsonb(jsonable_encoder(details or {}))),
    )


# ---------------------------------------------------------------- CREATE
def create_booking(user_id: int, data, idem_key: str | None):
    """Возвращает (booking_dict, replayed: bool)."""
    with database.pool.connection() as conn:  # ---- BEGIN
        if idem_key:
            h = request_hash(data)
            # Пытаемся "занять" ключ. Если такой запрос идёт параллельно,
            # PostgreSQL заставит второй ждать, пока первая транзакция завершится.
            claimed = conn.execute(
                "INSERT INTO idempotency_keys (key, user_id, request_hash) "
                "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING key",
                (idem_key, user_id, h),
            ).fetchone()
            if claimed is None:  # ключ уже использован -> отдаём старый ответ
                old = conn.execute(
                    "SELECT request_hash, response FROM idempotency_keys "
                    "WHERE key = %s AND user_id = %s",
                    (idem_key, user_id),
                ).fetchone()
                if old["request_hash"] != h:
                    raise HTTPException(
                        422, "Idempotency-Key reused with a different request body"
                    )
                return old["response"], True

        room = conn.execute(
            "SELECT is_active FROM resources WHERE id = %s", (data.room_id,)
        ).fetchone()
        if room is None:
            raise HTTPException(404, "Room not found")
        if not room["is_active"]:
            raise HTTPException(409, "Room is not available for booking (inactive)")

        try:
            booking = conn.execute(
                "INSERT INTO bookings (user_id, room_id, start_time, end_time, purpose) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING *",
                (user_id, data.room_id, data.start_time, data.end_time, data.purpose),
            ).fetchone()
        except ExclusionViolation:
            raise HTTPException(409, "Room is already booked for this time")
        except ForeignKeyViolation:
            raise HTTPException(404, "Room not found")

        _audit(conn, user_id, "CREATE", booking["id"], data.model_dump(mode="json"))

        booking = jsonable_encoder(booking)
        if idem_key:
            conn.execute(
                "UPDATE idempotency_keys SET status_code = 201, response = %s "
                "WHERE key = %s AND user_id = %s",
                (Jsonb(booking), idem_key, user_id),
            )
        return booking, False
    # ---- COMMIT (или ROLLBACK, если было исключение)


# ---------------------------------------------------------------- READ
def get_booking(booking_id: int, user):
    with database.pool.connection() as conn:
        b = conn.execute("SELECT * FROM bookings WHERE id = %s", (booking_id,)).fetchone()
    if not b:
        raise HTTPException(404, "Booking not found")
    if b["user_id"] != user.id and not user.is_admin:
        raise HTTPException(403, "Not your booking")
    return b


def list_my_bookings(user_id, status=None, room_id=None, limit=50, offset=0):
    sql = "SELECT * FROM bookings WHERE user_id = %s"
    params: list = [user_id]
    if status:
        sql += " AND status = %s"
        params.append(status)
    if room_id:
        sql += " AND room_id = %s"
        params.append(room_id)
    sql += " ORDER BY start_time DESC LIMIT %s OFFSET %s"
    params += [limit, offset]
    with database.pool.connection() as conn:
        return conn.execute(sql, params).fetchall()


# ---------------------------------------------------------------- UPDATE
def update_booking(booking_id: int, user, data):
    with database.pool.connection() as conn:
        # FOR UPDATE = блокируем строку, пока транзакция не закончится
        b = conn.execute(
            "SELECT * FROM bookings WHERE id = %s FOR UPDATE", (booking_id,)
        ).fetchone()
        if not b:
            raise HTTPException(404, "Booking not found")
        if b["user_id"] != user.id and not user.is_admin:
            raise HTTPException(403, "Not your booking")
        if b["status"] != "CONFIRMED":
            raise HTTPException(409, "Cancelled booking cannot be changed")

        start = data.start_time or b["start_time"]
        end = data.end_time or b["end_time"]
        purpose = data.purpose if data.purpose is not None else b["purpose"]
        if end <= start:
            raise HTTPException(422, "end_time must be after start_time")

        try:
            updated = conn.execute(
                "UPDATE bookings SET start_time=%s, end_time=%s, purpose=%s, "
                "updated_at=now() WHERE id=%s RETURNING *",
                (start, end, purpose, booking_id),
            ).fetchone()
        except ExclusionViolation:
            raise HTTPException(409, "Room is already booked for this time")

        _audit(conn, user.id, "UPDATE", booking_id, {"start": start, "end": end})
        return updated


# ---------------------------------------------------------------- CANCEL
def cancel_booking(booking_id: int, user):
    with database.pool.connection() as conn:
        b = conn.execute(
            "SELECT * FROM bookings WHERE id = %s FOR UPDATE", (booking_id,)
        ).fetchone()
        if not b:
            raise HTTPException(404, "Booking not found")
        if b["user_id"] != user.id and not user.is_admin:
            raise HTTPException(403, "Not your booking")
        if b["status"] == "CANCELLED":
            return b  # повторная отмена безопасна
        cancelled = conn.execute(
            "UPDATE bookings SET status='CANCELLED', updated_at=now() "
            "WHERE id=%s RETURNING *",
            (booking_id,),
        ).fetchone()
        _audit(conn, user.id, "CANCEL", booking_id)
        return cancelled


# ---------------------------------------------------------------- AVAILABILITY
def check_availability(room_id: int, start, end):
    """Свободна ли комната + список занятых интервалов, которые мешают."""
    with database.pool.connection() as conn:
        room = conn.execute("SELECT id FROM resources WHERE id = %s", (room_id,)).fetchone()
        if not room:
            raise HTTPException(404, "Room not found")
        conflicts = conn.execute(
            "SELECT id, start_time, end_time FROM bookings "
            "WHERE room_id = %s AND status = 'CONFIRMED' "
            "AND tstzrange(start_time, end_time) && tstzrange(%s, %s) "
            "ORDER BY start_time",
            (room_id, start, end),
        ).fetchall()
    return {"room_id": room_id, "available": not conflicts, "conflicts": conflicts}
