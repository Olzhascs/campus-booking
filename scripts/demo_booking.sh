#!/usr/bin/env bash
# Сквозная демонстрация всей системы через Nginx (модули 1 + 2 + инфраструктура).
# Нужны только bash и curl. Запуск из корня проекта:  bash scripts/demo_booking.sh
set -u
B="${BASE_URL:-http://localhost:8080}"
TMP=$(mktemp -d)

title() {
    # SHOT_DIR задан -> режим съёмки скриншотов: новый экран перед группой разделов
    [ -n "${SHOT_DIR:-}" ] && [ "${2:-}" = "new" ] && clear
    printf '\n\033[1;36m=== %s ===\033[0m\n' "$1"
}
shot() {  # пауза для скриншота (только в режиме съёмки)
    [ -z "${SHOT_DIR:-}" ] && return
    touch "$SHOT_DIR/.ready_$1"
    for _ in $(seq 1 240); do [ -f "$SHOT_DIR/.go_$1" ] && break; sleep 0.5; done
    rm -f "$SHOT_DIR/.go_$1" "$SHOT_DIR/.ready_$1"
}
json_field() { grep -o "\"$1\":\"\{0,1\}[^\",}]*" | head -1 | sed -E "s/^\"$1\":\"?//"; }
login() {
    curl -s -X POST "$B/auth/login" -H 'Content-Type: application/json' \
        -d "{\"email\":\"$1\",\"password\":\"$2\"}" | json_field access_token
}

title "1. Вход (JWT, модуль Участника №1)" new
ADMIN=$(login admin@university.kz Admin12345)
STUDENT=$(login student@university.kz Student12345)
TEACHER=$(login teacher@university.kz Teacher12345)
echo "admin, student, teacher: токены получены (${#STUDENT} символов)"
echo -n "Попытка зарегистрироваться сразу как admin -> HTTP "
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$B/auth/register" -H 'Content-Type: application/json' \
    -d '{"email":"hacker@university.kz","full_name":"Хакер","password":"Pass12345","role":"admin"}'

title "2. Один токен принимают все 3 экземпляра backend"
for _ in 1 2 3 4 5 6; do
    curl -s -D - -o /dev/null "$B/auth/me" -H "Authorization: Bearer $STUDENT" | grep -i '^x-instance-id' | tr -d '\r'
done | sort | uniq -c

shot 16_jwt_login

title "3. Админ создаёт аудиторию, студент видит её в списке (чтение с реплики)" new
CODE="DEMO$(date +%H%M%S)"
ROOM=$(curl -s -X POST "$B/resources" -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
    -d "{\"code\":\"$CODE\",\"name\":\"Аудитория для защиты\",\"building\":\"Z\",\"capacity\":30,\"type_id\":1}" | json_field id)
echo "Создана аудитория $CODE, id=$ROOM"
sleep 0.3
curl -s "$B/resources?building=Z&limit=200" -H "Authorization: Bearer $STUDENT" | grep -o "\"code\":\"$CODE\"" | head -1

SLOT_DAY=$(( (RANDOM % 28) + 1 )); SLOT_DAY=$(printf '%02d' $SLOT_DAY)
BODY="{\"room_id\":$ROOM,\"start_time\":\"2027-09-${SLOT_DAY}T09:00:00+05:00\",\"end_time\":\"2027-09-${SLOT_DAY}T10:30:00+05:00\",\"purpose\":\"Защита проекта\"}"

title "4. 20 одновременных броней на одно время (модуль Участника №2)"
for i in $(seq 1 20); do
    curl -s -o /dev/null -D "$TMP/h$i" -w '%{http_code}\n' -X POST "$B/bookings" \
        -H "Authorization: Bearer $STUDENT" -H 'Content-Type: application/json' -d "$BODY" > "$TMP/c$i" &
done
wait
echo "Коды ответов:"; cat "$TMP"/c* | sort | uniq -c | awk '{printf "   HTTP %s: %s\n", $2, $1}'
echo "Какие экземпляры обрабатывали:"; grep -hi '^x-instance-id' "$TMP"/h* | tr -d '\r' | sort | uniq -c
echo "-> выиграл ровно один запрос: двойную бронь не дал EXCLUDE-констрейнт PostgreSQL"

shot 17_parallel_booking

title "5. Идемпотентность: повтор запроса с тем же Idempotency-Key" new
KEY="demo-$(date +%s)"
BODY2="{\"room_id\":$ROOM,\"start_time\":\"2027-10-${SLOT_DAY}T09:00:00+05:00\",\"end_time\":\"2027-10-${SLOT_DAY}T10:00:00+05:00\"}"
for n in 1 2; do
    curl -s -D "$TMP/i$n" -X POST "$B/bookings" -H "Authorization: Bearer $STUDENT" \
        -H 'Content-Type: application/json' -H "Idempotency-Key: $KEY" -d "$BODY2" > "$TMP/ib$n"
    printf '   запрос %s: booking id=%s, %s %s\n' "$n" "$(json_field id < "$TMP/ib$n")" \
        "$(grep -i '^x-instance-id' "$TMP/i$n" | tr -d '\r')" "$(grep -i '^idempotent-replayed' "$TMP/i$n" | tr -d '\r')"
done

title "6. Проверка доступности, права доступа, отмена"
echo -n "Аудитория свободна в это время? "
curl -s -G "$B/rooms/$ROOM/availability" -H "Authorization: Bearer $STUDENT" \
    --data-urlencode "start=2027-09-${SLOT_DAY}T09:30:00+05:00" --data-urlencode "end=2027-09-${SLOT_DAY}T10:00:00+05:00" | json_field available
BID=$(curl -s "$B/bookings/me?status=CONFIRMED&room_id=$ROOM" -H "Authorization: Bearer $STUDENT" | json_field id)
echo -n "Преподаватель пытается отменить чужую бронь #$BID -> HTTP "
curl -s -o /dev/null -w '%{http_code}\n' -X POST "$B/bookings/$BID/cancel" -H "Authorization: Bearer $TEACHER"
echo -n "Админ удаляет аудиторию, на которую есть брони -> HTTP "
curl -s -o /dev/null -w '%{http_code}\n' -X DELETE "$B/resources/$ROOM" -H "Authorization: Bearer $ADMIN"
echo -n "Студент отменяет свою бронь -> "
curl -s -X POST "$B/bookings/$BID/cancel" -H "Authorization: Bearer $STUDENT" | json_field status

shot 18_idempotency_rights

title "7. Журнал аудита (audit_logs)" new
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c \
    "SELECT id, user_id, action, booking_id, created_at FROM audit_logs ORDER BY id DESC LIMIT 5;" 2>/dev/null \
    || echo "(нужен docker compose)"

shot 19_audit_log

rm -rf "$TMP"
echo; echo "Готово."
