# Booking Module — Campus Booking & Resource Allocation

FastAPI + PostgreSQL. Бронирование помещений университета.

## Запуск (одна команда)
```bash
docker compose up --build
```
Swagger UI: http://localhost:8000/docs  (OpenAPI JSON: /openapi.json)

## Запуск тестов
```bash
docker compose up -d db
python -m venv .venv && .venv\Scripts\activate      # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
pytest -v --cov=app --cov-report=term-missing        # результаты + покрытие
pytest -v --cov=app --cov-report=html                # htmlcov/index.html для скриншота
```

## Как запомнить код — 3 идеи
1. **Нет двойной брони** → `EXCLUDE USING gist` в `migrations/001_init.sql`. БД сама отклоняет пересечение времени в одной комнате (→ HTTP 409).
2. **Одна операция = одна транзакция** → `with pool.connection()` в `services.py` (выход = COMMIT, ошибка = ROLLBACK). `SELECT ... FOR UPDATE` блокирует строку при изменении/отмене.
3. **Безопасный повтор** → заголовок `Idempotency-Key`: первый запрос занимает ключ в `idempotency_keys` и сохраняет ответ, повторы получают тот же ответ.

## Карта файлов
| Файл | Что внутри |
|---|---|
| `app/routes.py` | эндпоинты (тонкий слой) |
| `app/services.py` | вся логика и SQL |
| `app/schemas.py` | валидация входа |
| `app/auth.py` | заглушка auth (заменить на JWT коллеги) |
| `app/database.py` | пул соединений + миграции |
| `migrations/001_init.sql` | таблицы, констрейнты, seed |
| `tests/` | unit, API, concurrency |

## Эндпоинты
Заголовки: `X-User-Id`, `X-User-Role` (user/admin) — пока нет модуля Auth.

| Метод | URL | Описание |
|---|---|---|
| POST | `/bookings` | создать (опц. `Idempotency-Key`) → 201 / 409 / 422 |
| GET | `/bookings/me?status=&room_id=&limit=&offset=` | мои брони |
| GET | `/bookings/{id}` | одна бронь (владелец/admin) |
| PATCH | `/bookings/{id}` | изменить время/цель |
| POST | `/bookings/{id}/cancel` | отменить (повтор безопасен) |
| GET | `/rooms/{id}/availability?start=&end=` | свободна ли комната |

## Пример
```bash
curl -X POST localhost:8000/bookings -H "Content-Type: application/json" \
 -H "X-User-Id: 1" -H "Idempotency-Key: abc-1" \
 -d '{"room_id":1,"start_time":"2027-02-01T10:00:00+00:00","end_time":"2027-02-01T11:00:00+00:00"}'
```

## Интеграция с командой
- `rooms` — заглушка с seed; если у коллеги есть своя таблица, замените `CREATE TABLE rooms` на его миграцию (нужен только `id`).
- Auth: поменять только `get_current_user` в `app/auth.py`.
- AI-use statement: добавьте в корневой README проекта (какие инструменты и для чего).
