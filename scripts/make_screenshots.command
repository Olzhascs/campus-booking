#!/usr/bin/env bash
# Запускает систему, прогоняет демонстрацию и сам сохраняет скриншоты окна Терминала
# в папку screenshots/. macOS: двойной клик по файлу в Finder.
# При первом запуске macOS спросит разрешение "Запись экрана" для Терминала — разрешите
# (Системные настройки → Конфиденциальность и безопасность → Запись экрана),
# затем запустите скрипт ещё раз.

cd "$(dirname "$0")/.." || exit 1
BASE_URL="http://localhost:8080"
OUT="screenshots"
mkdir -p "$OUT"
rm -f "$OUT"/.ready_* "$OUT"/.go_*


shot() {
    # Пауза для скриншота: ждём сигнал (файл screenshots/.go_<имя>) или 2 минуты
    touch "$OUT/.ready_$1"
    for _ in $(seq 1 240); do [ -f "$OUT/.go_$1" ] && break; sleep 0.5; done
    rm -f "$OUT/.go_$1" "$OUT/.ready_$1"
}

title() { clear; printf '\033[1;36m=== %s ===\033[0m\n\n' "$1"; }

distribution() {
    for _ in $(seq 1 30); do
        curl -s -m 5 "$BASE_URL/api/info" | sed -E 's/.*"instance":"([^"]+)".*/\1/'; echo
    done | sort | uniq -c | awk '{printf "   %-10s %3d запросов\n", $2, $1}'
}

if ! docker info >/dev/null 2>&1; then
    echo "Docker не запущен. Откройте Docker Desktop, дождитесь зелёного статуса и запустите скрипт снова."
    read -r -p "Enter для выхода"; exit 1
fi

title "Сборка и запуск всей системы одной командой"
echo "$ docker compose up -d --build"
docker compose --progress plain up -d --build 2>&1 | tee "$OUT/compose_up.log"
title "Сборка и запуск всей системы одной командой"
echo "$ docker compose up -d --build"
grep -E "Built|Started|Healthy|Running|Created|Exited|naming to|DONE [0-9]" "$OUT/compose_up.log" | grep -v "^#[0-9]* DONE 0.0s" | tail -n 22
echo; echo "Жду, пока nginx станет healthy..."
for _ in $(seq 1 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q nginx)" 2>/dev/null)" = "healthy" ] && break
    sleep 3
done
shot "01_compose_up"

title "Все контейнеры запущены"
echo "$ docker compose ps"
docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}"
shot "02_compose_ps"

title "Балансировка нагрузки: 9 запросов через Nginx"
printf '%-4s %-22s %-11s %-14s %s\n' "#" "X-Upstream (nginx)" "instance" "this_instance" "all_instances"
for i in $(seq 1 9); do
    up=$(curl -s -D - "$BASE_URL/api/info" -o /tmp/cb_body | grep -i "x-upstream" | tr -d '\r' | awk '{print $2}')
    inst=$(sed -E 's/.*"instance":"([^"]+)".*/\1/' /tmp/cb_body)
    this=$(sed -E 's/.*"this_instance":([0-9]+).*/\1/' /tmp/cb_body)
    all=$(sed -E 's/.*"all_instances":([0-9]+).*/\1/' /tmp/cb_body)
    printf '%-4s %-22s %-11s %-14s %s\n' "$i" "$up" "$inst" "$this" "$all"
done
echo; echo "Распределение 30 запросов:"; distribution
shot "03_load_balancing"

title "Отказ экземпляра: docker compose stop backend2"
docker compose stop backend2
sleep 2
echo; echo "30 запросов после отказа (коды ответов):"
for _ in $(seq 1 30); do curl -s -o /dev/null -m 5 -w '%{http_code}\n' "$BASE_URL/api/info"; done | sort | uniq -c | awk '{printf "   HTTP %s: %s\n", $2, $1}'
echo; echo "Распределение:"; distribution
echo; docker compose ps backend1 backend2 backend3 --format "table {{.Name}}\t{{.Status}}"
shot "04_failover_backend2_down"

title "Восстановление: docker compose start backend2"
docker compose start backend2
for _ in $(seq 1 30); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q backend2)")" = "healthy" ] && break
    sleep 2
done
echo; echo "Распределение 30 запросов:"; distribution
shot "05_backend2_recovered"

title "Репликация PostgreSQL: primary → replica"
MARK="booking-test-$(date +%H%M%S)"
echo "1) Запись на PRIMARY:"
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c \
  "CREATE TABLE IF NOT EXISTS repl_check(id serial PRIMARY KEY, marker text, created_at timestamptz DEFAULT now());" \
  -c "INSERT INTO repl_check(marker) VALUES ('$MARK') RETURNING *;"
sleep 1
echo "2) Чтение с REPLICA:"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c \
  "SELECT * FROM repl_check WHERE marker = '$MARK';"
echo "3) Запись в REPLICA (ожидается ошибка read-only):"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c "INSERT INTO repl_check(marker) VALUES ('x');" 2>&1
shot "06_replication_data"

title "Статус репликации"
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c \
  "SELECT application_name, client_addr, state, sync_state, pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS lag_bytes FROM pg_stat_replication;"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c "SELECT pg_is_in_recovery() AS is_replica;"
echo "$ curl $BASE_URL/api/infra/replication"
curl -s "$BASE_URL/api/infra/replication"; echo
shot "07_replication_status"

title "Redis: общее состояние для всех экземпляров"
echo "$ redis-cli MGET requests:backend-1 requests:backend-2 requests:backend-3 requests:total"
docker compose exec -T redis redis-cli MGET requests:backend-1 requests:backend-2 requests:backend-3 requests:total
echo; echo "$ redis-cli INFO keyspace / memory"
docker compose exec -T redis redis-cli INFO keyspace
docker compose exec -T redis redis-cli INFO memory | grep -E "used_memory_human|maxmemory_human|maxmemory_policy"
shot "08_redis"

title "Отказ Redis: система работает в деградированном режиме"
docker compose stop redis
echo; echo "$ curl $BASE_URL/health"
curl -s -w '\n   HTTP %{http_code}\n' "$BASE_URL/health"
docker compose start redis >/dev/null
shot "09_redis_down_degraded"

title "Логи Nginx: какой upstream обработал запрос"
docker compose logs nginx --no-log-prefix --tail 15 | grep upstream
shot "10_nginx_logs"

title "Ресурсы контейнеров"
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}"
shot "11_docker_stats"

clear
echo "Готово. Скриншоты в папке: $(pwd)/$OUT"
ls -1 "$OUT"
echo
echo "Ещё 2 скриншота сделайте вручную (Cmd+Shift+4, затем пробел и клик по окну):"
echo "  - браузер: $BASE_URL/docs"
echo "  - Docker Desktop → Containers (группа campus-booking)"
open "$BASE_URL/docs"
read -r -p "Enter для выхода"
