-- Все команды идемпотентны (IF NOT EXISTS), можно запускать при каждом старте.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- rooms: минимальная таблица-заглушка (её владелец — модуль ресурсов).
-- Нужна, чтобы у bookings был настоящий FOREIGN KEY.
CREATE TABLE IF NOT EXISTS rooms (
    id        SERIAL PRIMARY KEY,
    name      TEXT UNIQUE NOT NULL,
    capacity  INT  NOT NULL CHECK (capacity > 0)
);

-- 1) bookings
CREATE TABLE IF NOT EXISTS bookings (
    id          BIGSERIAL PRIMARY KEY,
    user_id     INT  NOT NULL,
    room_id     INT  NOT NULL REFERENCES rooms(id),
    start_time  TIMESTAMPTZ NOT NULL,
    end_time    TIMESTAMPTZ NOT NULL,
    purpose     TEXT,
    status      TEXT NOT NULL DEFAULT 'CONFIRMED'
                CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_time > start_time),

    -- ГЛАВНАЯ ЗАЩИТА ОТ ДВОЙНОГО БРОНИРОВАНИЯ:
    -- в одной комнате не могут пересекаться интервалы активных броней.
    -- Работает на уровне БД, поэтому гонки между запросами невозможны.
    CONSTRAINT no_double_booking EXCLUDE USING gist (
        room_id WITH =,
        tstzrange(start_time, end_time) WITH &&
    ) WHERE (status = 'CONFIRMED')
);
CREATE INDEX IF NOT EXISTS idx_bookings_user ON bookings (user_id, start_time);

-- 2) idempotency_keys
CREATE TABLE IF NOT EXISTS idempotency_keys (
    key           TEXT NOT NULL,
    user_id       INT  NOT NULL,
    request_hash  TEXT NOT NULL,      -- хэш тела запроса
    status_code   INT,                -- сохранённый ответ
    response      JSONB,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (key, user_id)
);

-- 3) audit_logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id          BIGSERIAL PRIMARY KEY,
    user_id     INT  NOT NULL,
    action      TEXT NOT NULL,        -- CREATE / UPDATE / CANCEL
    booking_id  BIGINT,
    details     JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- seed
INSERT INTO rooms (name, capacity) VALUES
    ('Lab 101', 30), ('Lecture Hall A', 120), ('Meeting Room 3', 8)
ON CONFLICT (name) DO NOTHING;
