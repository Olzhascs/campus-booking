#!/usr/bin/env bash
# Ручной failover БД: если primary упал, повышаем реплику до primary.
# После этого нужно перенаправить запись backend на новый primary
# (DATABASE_URL -> postgres-replica) и пересоздать backend:
#   docker compose up -d --force-recreate backend1 backend2 backend3
# В production это делают автоматически Patroni / repmgr / pg_auto_failover.
set -e
echo "Повышаю postgres-replica до primary..."
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c "SELECT pg_promote();"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -tAc "SELECT CASE WHEN pg_is_in_recovery() THEN 'всё ещё реплика' ELSE 'теперь PRIMARY' END;"
