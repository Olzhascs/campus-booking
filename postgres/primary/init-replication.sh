#!/bin/bash
# Выполняется один раз при первой инициализации primary
# (официальный образ postgres запускает скрипты из /docker-entrypoint-initdb.d).
set -e

echo ">>> Создаю пользователя для репликации: ${REPLICATION_USER}"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE ${REPLICATION_USER} WITH REPLICATION LOGIN PASSWORD '${REPLICATION_PASSWORD}';
    SELECT pg_create_physical_replication_slot('replica1_slot');
EOSQL

echo ">>> Разрешаю подключение реплики в pg_hba.conf"
echo "host replication ${REPLICATION_USER} all scram-sha-256" >> "$PGDATA/pg_hba.conf"
