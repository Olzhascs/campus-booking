# Доказательства выполнения — чек-лист скриншотов

Сервер должен быть запущен: `.\run.ps1`

| № | Что снять | Где |
|---|---|---|
| 1 | Общий вид Swagger UI со всеми эндпоинтами | http://127.0.0.1:8000/docs |
| 2 | Успешная регистрация, ответ 201 | `POST /auth/register` в Swagger |
| 3 | Попытка зарегистрировать тот же email, ответ 409 | там же |
| 4 | Успешный вход, виден access_token | `POST /auth/login` |
| 5 | Кнопка Authorize с вставленным токеном | Swagger, кнопка Authorize |
| 6 | Профиль текущего пользователя | `GET /users/me` |
| 7 | Запрос без токена, ответ 401 | `GET /users/me` без Authorize |
| 8 | Создание аудитории админом, ответ 201 | `POST /resources` |
| 9 | Список аудиторий | `GET /resources` |
| 10 | Фильтр по типу и вместимости | `GET /resources?type_name=lab&min_capacity=15` |
| 11 | Редактирование аудитории | `PUT /resources/1` |
| 12 | Удаление аудитории, ответ 204 | `DELETE /resources/1` |
| 13 | Студент пытается создать аудиторию, ответ 403 | войти студентом, `POST /resources` |
| 14 | Таблица users в PostgreSQL | pgAdmin или psql: `SELECT id, email, full_name, role_id, is_active FROM users;` |
| 15 | Таблица roles | `SELECT * FROM roles;` |
| 16 | Таблица resources | `SELECT * FROM resources;` |
| 17 | Таблица resource_types | `SELECT * FROM resource_types;` |
| 18 | Видно, что пароли захешированы | `SELECT email, hashed_password FROM users;` |
| 19 | Результат прогона тестов, 39 passed | `.\test.ps1` |

## Команды psql для скриншотов

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -d campus_booking
```

```sql
\dt
SELECT id, email, full_name, role_id, is_active FROM users;
SELECT email, hashed_password FROM users;
SELECT * FROM roles;
SELECT * FROM resource_types;
SELECT id, code, name, building, floor, capacity, type_id FROM resources;
```
