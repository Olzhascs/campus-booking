#!/usr/bin/env bash
# Демонстрационный тест инфраструктуры (удобно для скриншотов).
# Запуск из корня проекта:  bash scripts/test_all.sh
set -u
BASE_URL="${BASE_URL:-http://localhost:8080}"
N="${N:-30}"

line() { printf '\n==================== %s ====================\n' "$1"; }

distribution() {
    local ok=0 fail=0
    declare -A dist=()
    for _ in $(seq 1 "$N"); do
        body=$(curl -s -m 5 -w '|%{http_code}' "$BASE_URL/api/info")
        code="${body##*|}"
        if [ "$code" = "200" ]; then
            inst=$(echo "$body" | sed -E 's/.*"instance":"([^"]+)".*/\1/')
            dist[$inst]=$(( ${dist[$inst]:-0} + 1 ))
            ok=$((ok + 1))
        else
            fail=$((fail + 1))
        fi
    done
    for k in "${!dist[@]}"; do printf '  %-10s %3d запросов\n' "$k" "${dist[$k]}"; done | sort
    printf '  успешно: %d, ошибок: %d\n' "$ok" "$fail"
}

line "1. Состояние контейнеров"
docker compose ps

line "2. Health check через Nginx"
curl -s "$BASE_URL/health"; echo

line "3. Балансировка нагрузки ($N запросов)"
distribution

line "4. Отказ одного экземпляра: останавливаю backend2"
docker compose stop backend2
sleep 2
distribution
echo "  -> запросы продолжают обслуживаться backend-1 и backend-3"

line "5. Восстановление: запускаю backend2"
docker compose start backend2
echo "  жду healthcheck..."
for _ in $(seq 1 30); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q backend2)")" = "healthy" ] && break
    sleep 2
done
distribution

line "6. Репликация PostgreSQL"
MARK="check-$(date +%s)"
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c \
  "CREATE TABLE IF NOT EXISTS repl_check(id serial PRIMARY KEY, marker text, created_at timestamptz DEFAULT now());
   INSERT INTO repl_check(marker) VALUES ('$MARK');" >/dev/null
sleep 1
echo "  Запись на PRIMARY: '$MARK'. Читаю с REPLICA:"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c \
  "SELECT id, marker, created_at FROM repl_check WHERE marker = '$MARK';"
echo "  Попытка записи в REPLICA (должна быть ошибка read-only):"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c \
  "INSERT INTO repl_check(marker) VALUES ('x');" 2>&1 | grep -i "read-only" || true
echo "  Статус репликации на primary:"
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c \
  "SELECT application_name, state, sync_state, pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS lag_bytes FROM pg_stat_replication;"

line "7. Redis: общее состояние для всех экземпляров"
docker compose exec -T redis redis-cli MGET requests:backend-1 requests:backend-2 requests:backend-3 requests:total

line "8. Отказ Redis (система деградирует, но работает)"
docker compose stop redis
curl -s "$BASE_URL/health"; echo
docker compose start redis

echo; echo "Готово."
