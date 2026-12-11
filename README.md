# Campus Booking & Resource Allocation

Распределённая система бронирования университетских помещений. Итоговая работа команды из трёх модулей:

| Участник | Модуль | Где в проекте |
|---|---|---|
| №1 | **Users & Resource Management**: регистрация, JWT, роли Student / Teacher / Admin, CRUD аудиторий | `backend/app/modules/users/` |
| №2 | **Booking Management**: брони, отмена, изменение, доступность, защита от двойной брони, Idempotency Keys | `backend/app/modules/booking/` |
| №3 | **Distributed Infrastructure**: Docker, Nginx, 3 экземпляра backend, репликация PostgreSQL, Redis | `docker-compose.yml`, `nginx/`, `redis/`, `postgres/`, `backend/app/core/` |

![HLD](docs/participant3_infrastructure/hld-architecture.png)

## Запуск одной командой

Нужен **Docker Desktop**.

```bash
docker compose up -d --build
```

Первый запуск занимает несколько минут: скачиваются образы. После этого:

| Адрес | Что это |
|---|---|
| http://localhost:8080/docs | Swagger UI со всеми модулями |
| http://localhost:8080/health | здоровье экземпляра: primary, реплика, Redis |
| http://localhost:8080/api/info | какой экземпляр backend ответил |
| localhost:15432 / 15433 | PostgreSQL primary / replica (campus / campus_pass) |

Остановить: `docker compose down`. Удалить вместе с данными: `docker compose down -v`.

### Демо-аккаунты (создаются автоматически)

| Роль | Email | Пароль |
|---|---|---|
| admin | admin@university.kz | Admin12345 |
| teacher | teacher@university.kz | Teacher12345 |
| student | student@university.kz | Student12345 |

В Swagger: `POST /auth/login`, затем кнопка **Authorize** (username = email).

## Как модули связаны

```
Клиент ──► Nginx :8080 ──► backend1 / backend2 / backend3   (один и тот же образ)
                              │  /auth, /users, /resources  ── модуль 1 (SQLAlchemy)
                              │  /bookings, /rooms/{id}/availability ── модуль 2 (psycopg, чистый SQL)
                              ▼
          PostgreSQL primary (запись) ──WAL──► replica (чтение списков)      Redis (общее состояние)
```

- **Один JWT на всю систему.** Токен выдаёт модуль 1, модуль 2 использует его в `Authorization: Bearer ...`. Секрет общий (`SECRET_KEY` в `.env`), поэтому токен принимает любой из трёх экземпляров.
- **Аудитории = `resources`.** `bookings.room_id` — внешний ключ на `resources(id)`. Неактивную аудиторию забронировать нельзя (409). Аудиторию, на которую есть брони, удалить нельзя (409).
- **Запись и строгие чтения идут на primary**: брони, проверка доступности. **Списки** аудиторий и типов читаются с реплики (`get_read_db`).
- **Миграции.** Сервис `migrate` запускается один раз до backend и выполняет 3 шага: таблицы модуля 1 → демо-данные → SQL-миграции модуля 2.
- **Двойная бронь невозможна даже при 3 экземплярах.** Её запрещает `EXCLUDE USING gist` в PostgreSQL, а не код приложения.

## API

| Метод | URL | Доступ | Модуль |
|---|---|---|---|
| POST | `/auth/register` | все (кроме роли admin) | 1 |
| POST | `/auth/login` | все | 1 |
| GET | `/auth/me`, `/users/me` | авторизованные | 1 |
| GET / PUT / DELETE | `/users`, `/users/{id}` | admin | 1 |
| GET | `/resources` (фильтры: тип, вместимость, корпус) | все роли | 1 |
| POST / PUT / DELETE | `/resources`, `/resources/{id}` | admin | 1 |
| GET / POST / DELETE | `/resource-types` | чтение — все, изменение — admin | 1 |
| POST | `/bookings` (+ заголовок `Idempotency-Key`) | все роли | 2 |
| GET | `/bookings/me`, `/bookings/{id}` | владелец / admin | 2 |
| PATCH | `/bookings/{id}` | владелец / admin | 2 |
| POST | `/bookings/{id}/cancel` | владелец / admin | 2 |
| GET | `/rooms/{id}/availability?start=&end=` | все роли | 2 |
| GET | `/health`, `/api/info`, `/api/infra/replication` | все | 3 |

## Тестирование

```bash
# все unit-, API- и concurrency-тесты (внутри Docker, на отдельной БД campus_booking_test)
docker compose run --rm migrate python -m pytest -v tests/users tests/booking

# сквозная демонстрация через Nginx: вход, 20 одновременных броней, идемпотентность, права
bash scripts/demo_booking.sh

# инфраструктура: балансировка, отказ backend2, репликация, отказ Redis
bash scripts/test_all.sh            # Windows: powershell -ExecutionPolicy Bypass -File scripts\test_all.ps1
```

| Набор | Тестов | Что проверяет |
|---|---|---|
| `tests/users` | 39 | регистрация, вход, JWT, RBAC, CRUD и фильтры аудиторий |
| `tests/booking` | 22 | бизнес-логика, API с JWT, 20 параллельных броней → 1 успех, идемпотентность |
| `tests/test_infrastructure.py` | 6 | балансировка, Redis, репликация, отказ экземпляра (нужна поднятая система) |

## Скриншоты

| Файл | Что показывает |
|---|---|
| `14_final_compose_ps` | Все контейнеры healthy, миграции обоих модулей, `modules: ["users","booking"]` |
| `15_tests` | 61 автотест (39 модуля 1 + 22 модуля 2) в Docker — все прошли |
| `16_jwt_login` | Вход по JWT; регистрация как admin запрещена; токен принимают все 3 экземпляра |
| `17_parallel_booking` | 20 одновременных броней через 3 экземпляра → 1 × 201, 19 × 409 |
| `18_idempotency_rights` | Повтор с Idempotency-Key на другом экземпляре → та же бронь; права доступа; отмена |
| `19_audit_log` | Таблица `audit_logs` |
| `20_swagger_all_modules` | Swagger: эндпоинты всех трёх участников |
| `21_swagger_create_booking` | Бронирование через Swagger с JWT и Idempotency-Key, ответ через Nginx |
| `01`–`13` | Инфраструктура: балансировка, отказ backend2, репликация, Redis, логи Nginx |

## Структура

```
docker-compose.yml          вся система: nginx, backend1..3, migrate, postgres-primary/replica, redis
.env                        пароли, порты, SECRET_KEY (учебные значения)
nginx/nginx.conf            балансировка least_conn, повтор на другой экземпляр, rate limit
redis/redis.conf            AOF, лимит памяти
postgres/primary|replica    настройка потоковой репликации
backend/
  Dockerfile
  app/main.py               точка входа: подключает модули, /health, /api/info
  app/migrate.py            таблицы и демо-данные (запускается один раз)
  app/core/                 db.py (primary/реплика), redis_client.py, config.py — Участник №3
  app/modules/users/        модуль Участника №1
  app/modules/booking/      модуль Участника №2 (+ migrations/001_init.sql)
  tests/users, tests/booking, tests/test_infrastructure.py
scripts/                    demo_booking.sh, test_all.sh/.ps1, make_screenshots.command, promote_replica.sh
docs/
  participant1_users/       описание модуля 1, отчёт
  participant2_booking/     описание модуля 2
  participant3_infrastructure/  CAP/PACELC анализ, HLD-диаграмма
  Campus_Booking_Final_Report.docx
screenshots/                скриншоты: 01–13 инфраструктура, 14–21 объединённая система
```

## Что изменено при объединении

- Модуль 2 раньше брал пользователя из заголовков `X-User-Id` / `X-User-Role` (заглушка). Теперь он использует JWT модуля 1.
- Модуль 2 раньше ссылался на собственную таблицу `rooms`. Теперь `bookings.room_id` ссылается на `resources(id)` модуля 1.
- Модуль 1: запрещена саморегистрация с ролью `admin`. Раньше любой мог зарегистрироваться администратором.
- Модуль 1: удаление аудитории, на которую есть брони, возвращает 409, а не 500.
- Модуль 2: пул соединений уменьшен до 5 на процесс (3 контейнера × 2 воркера). Лимит PostgreSQL поднят до 200 соединений, на реплике стоит такой же: если у реплики `max_connections` меньше, чем у primary, PostgreSQL ставит репликацию на паузу.
- Тесты обоих модулей запускаются вместе и на отдельной тестовой базе, рабочие данные не трогают.
- Скрипты `setup.ps1`, `run.ps1`, `.bat` модуля 1 и отдельный `docker-compose.yml` модуля 2 не перенесены: вся система запускается общим `docker compose`.

## Частые проблемы

- **`bad interpreter` или `\r` в логах postgres на Windows.** Shell-скрипты сохранились с окончаниями CRLF. Файл `.gitattributes` это предотвращает. Если файлы копировались не через git, пересохраните их с окончаниями LF и выполните `docker compose down -v && docker compose up -d --build`.
- **Порт 8080, 15432 или 15433 занят.** Поменяйте `HTTP_PORT` / `PG_PRIMARY_PORT` / `PG_REPLICA_PORT` в `.env`.
- **Реплика не стартует после смены паролей.** Выполните `docker compose down -v`, чтобы пересоздать тома.
