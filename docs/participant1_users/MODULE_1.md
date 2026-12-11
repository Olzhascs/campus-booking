# Модуль 1 — Users & Resource Management

Автор: Ермолаев Артем (Участник №1)
Проект: распределённая система бронирования аудиторий
Стек: Python 3.12, FastAPI, SQLAlchemy 2.0, PostgreSQL 16, PyJWT, bcrypt, pytest

> **В объединённой системе** модуль лежит в `backend/app/modules/users/`, работает за Nginx
> по адресу `http://localhost:8080` (а не `:8000`), списки `/resources` и `/resource-types`
> читаются с реплики PostgreSQL. Саморегистрация с ролью `admin` запрещена (HTTP 403):
> роль admin выдаёт существующий администратор через `PUT /users/{id}`.
> Аудиторию, на которую есть брони, удалить нельзя (HTTP 409) — её нужно деактивировать.

---

## 1. Назначение модуля

Модуль отвечает за «фундамент» всей системы: кто пользуется системой, с какими
правами, и какими помещениями система вообще управляет. Остальные участники
строят бронирование и расписание поверх этих таблиц и этого механизма авторизации.

Зона ответственности:
- регистрация и вход пользователей;
- хранение паролей в виде bcrypt-хешей;
- выпуск и проверка JWT-токенов;
- ролевая модель доступа (student / teacher / admin);
- справочник типов помещений;
- полный CRUD по аудиториям с фильтрацией.

---

## 2. Архитектура

Слоистая архитектура, каждый слой знает только о соседнем снизу:

```
HTTP-запрос
    │
    ▼
routers/        маршруты, коды ответов, подключение зависимостей
    │
    ▼
core/deps.py    аутентификация (JWT) и авторизация (RBAC)
    │
    ▼
schemas/        валидация входа и сериализация выхода (Pydantic v2)
    │
    ▼
models/         ORM-модели SQLAlchemy
    │
    ▼
PostgreSQL
```

Почему так:
- **routers** не знают, как устроен пароль или токен — они только объявляют
  зависимость `Depends(require_admin)`;
- **core/security.py** — единственное место, где есть bcrypt и JWT, поэтому
  алгоритм можно поменять, не трогая эндпоинты;
- **schemas** гарантируют, что наружу никогда не уйдёт `hashed_password`:
  в `UserOut` этого поля просто нет;
- сессия БД выдаётся через `Depends(get_db)` и закрывается автоматически,
  утечек соединений нет.

### Аутентификация

1. Пользователь шлёт `POST /auth/login` с email и паролем.
2. `verify_password` сравнивает пароль с bcrypt-хешем из БД.
3. При успехе выпускается JWT (HS256) с полезной нагрузкой
   `{sub: user_id, role: role_name, iat, exp}`.
4. Клиент шлёт токен в заголовке `Authorization: Bearer <token>`.
5. `get_current_user` разбирает токен, достаёт пользователя из БД и проверяет
   `is_active`. Протухший токен даёт 401 с `detail: "Token expired"`.

Важный момент: роль проверяется **по базе**, а не по полю `role` внутри токена.
Если админ понизит пользователя до студента, старый токен сразу теряет права —
не нужно ждать истечения срока.

### Авторизация (RBAC)

Реализована классом-зависимостью:

```python
class RoleChecker:
    def __init__(self, *allowed_roles): self.allowed_roles = set(allowed_roles)
    def __call__(self, user=Depends(get_current_user)):
        if user.role.name not in self.allowed_roles:
            raise HTTPException(403, ...)
        return user

require_admin   = RoleChecker("admin")
require_teacher = RoleChecker("teacher", "admin")
require_any     = RoleChecker("student", "teacher", "admin")
```

| Роль | Права |
|---|---|
| student | просмотр помещений, свой профиль |
| teacher | то же + функции преподавателя |
| admin | полный контроль над пользователями и ресурсами |

---

## 3. Схема базы данных

### roles
| Поле | Тип | Ограничения |
|---|---|---|
| id | integer | PK |
| name | varchar(32) | UNIQUE, NOT NULL, index |
| description | varchar(255) | |

Значения: `student`, `teacher`, `admin`.

### users
| Поле | Тип | Ограничения |
|---|---|---|
| id | integer | PK |
| email | varchar(255) | UNIQUE, NOT NULL, index |
| full_name | varchar(255) | NOT NULL |
| hashed_password | varchar(255) | NOT NULL, bcrypt |
| is_active | boolean | NOT NULL, default true |
| role_id | integer | FK → roles.id, ON DELETE RESTRICT |
| created_at | timestamptz | NOT NULL, default now |

### resource_types
| Поле | Тип | Ограничения |
|---|---|---|
| id | integer | PK |
| name | varchar(64) | UNIQUE, NOT NULL, index |
| description | varchar(255) | |

Значения: `lecture_hall`, `lab`, `meeting_room`, `gym`.

### resources
| Поле | Тип | Ограничения |
|---|---|---|
| id | integer | PK |
| code | varchar(32) | NOT NULL, index |
| name | varchar(255) | NOT NULL |
| building | varchar(64) | NOT NULL, index |
| floor | integer | NOT NULL, default 1 |
| capacity | integer | NOT NULL, index |
| description | text | |
| is_active | boolean | NOT NULL, default true |
| type_id | integer | FK → resource_types.id, ON DELETE RESTRICT, index |
| created_at | timestamptz | NOT NULL, default now |

Составное ограничение `UNIQUE (building, code)` — в одном корпусе не может быть
двух аудиторий с одинаковым номером, но «301» в корпусе A и в корпусе B жить могут.

### Связи

```
roles 1 ──< users
resource_types 1 ──< resources
```

`ON DELETE RESTRICT` на обоих внешних ключах: нельзя удалить роль, пока на ней
висят пользователи, и нельзя удалить тип, пока на нём висят аудитории.

---

## 4. API Endpoints

Базовый URL: `http://127.0.0.1:8000`

### Аутентификация

| Метод | Endpoint | Доступ | Описание |
|---|---|---|---|
| POST | `/auth/register` | все | Регистрация, 201 |
| POST | `/auth/login` | все | Вход, возвращает JWT |
| GET | `/auth/me` | авторизованные | Текущий пользователь |

### Пользователи

| Метод | Endpoint | Доступ | Описание |
|---|---|---|---|
| GET | `/users/me` | авторизованные | Профиль |
| GET | `/users` | admin | Список с пагинацией |
| GET | `/users/{id}` | admin | Один пользователь |
| PUT | `/users/{id}` | admin | Изменить имя, роль, is_active |
| DELETE | `/users/{id}` | admin | Удалить (себя нельзя) |

### Типы помещений

| Метод | Endpoint | Доступ |
|---|---|---|
| GET | `/resource-types` | авторизованные |
| POST | `/resource-types` | admin |
| DELETE | `/resource-types/{id}` | admin |

### Аудитории

| Метод | Endpoint | Доступ | Описание |
|---|---|---|---|
| GET | `/resources` | авторизованные | Список + фильтры |
| GET | `/resources/{id}` | авторизованные | Одна аудитория |
| POST | `/resources` | admin | Создание, 201 |
| PUT | `/resources/{id}` | admin | Частичное изменение |
| DELETE | `/resources/{id}` | admin | Удаление, 204 |

Фильтры для `GET /resources`:
`type_id`, `type_name`, `min_capacity`, `max_capacity`, `building`,
`is_active`, `skip`, `limit`.

Пример: `/resources?type_name=lab&min_capacity=15&building=B`

### Коды ответов

| Код | Когда |
|---|---|
| 200 | успешное чтение или изменение |
| 201 | объект создан |
| 204 | объект удалён |
| 401 | нет токена, токен битый или протух |
| 403 | роли не хватает прав, либо пользователь деактивирован |
| 404 | объекта нет |
| 409 | дубликат email или пары (корпус, номер аудитории) |
| 422 | тело запроса не прошло валидацию |

---

## 5. Тестирование

`pytest`, 39 тестов, изолированная SQLite in-memory база — PostgreSQL для
прогона тестов не нужен. Зависимость `get_db` подменяется через
`app.dependency_overrides`.

| Файл | Что покрывает |
|---|---|
| `test_auth.py` | регистрация, дубликаты, слабый пароль, кривой email, факт хеширования, вход, неверный пароль |
| `test_jwt.py` | содержимое payload, чужая подпись, отсутствие токена, мусорный токен, протухший токен |
| `test_rbac.py` | что можно студенту, преподавателю и админу; блокировка деактивированного пользователя |
| `test_resources.py` | CRUD целиком, 404, 409 на дубликат, 400 на несуществующий тип, 422 на вместимость 0 |
| `test_filters.py` | фильтры по типу, вместимости, корпусу, пагинация, пустой результат |

Запуск: `.\test.ps1`

---

## 6. Что передаётся команде

Участники №2 и №3 могут опираться на:

- таблицу `users` (FK `user_id` для бронирований);
- таблицу `resources` (FK `resource_id` для бронирований);
- зависимость `get_current_user` — готовая проверка JWT;
- класс `RoleChecker` — готовая проверка прав для их эндпоинтов;
- `get_db` — общая сессия SQLAlchemy;
- `Base` из `app.core.database` — их модели должны наследоваться от него,
  иначе `create_all` их не увидит.

Пример подключения их роутера в `app/main.py`:

```python
from app.routers import bookings
app.include_router(bookings.router)
```

Пример защиты их эндпоинта:

```python
from app.core.deps import get_current_user, require_admin

@router.post("/bookings")
def create_booking(user = Depends(get_current_user)): ...
```
