#!/bin/bash
# Точка входа реплики: при первом запуске копирует данные с primary
# (pg_basebackup) и запускается в режиме hot standby (только чтение).
set -e

PRIMARY_HOST="${PRIMARY_HOST:-postgres-primary}"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
    echo ">>> Реплика пустая, жду primary (${PRIMARY_HOST})..."
    until pg_isready -h "$PRIMARY_HOST" -p 5432 -U "$POSTGRES_USER" >/dev/null 2>&1; do
        sleep 1
    done

    echo ">>> Делаю базовую копию с primary (pg_basebackup)"
    rm -rf "${PGDATA:?}"/*
    PGPASSWORD="$REPLICATION_PASSWORD" pg_basebackup \
        -h "$PRIMARY_HOST" -p 5432 \
        -U "$REPLICATION_USER" \
        -D "$PGDATA" \
        -Fp -Xs -P -R --checkpoint=fast \
        -S replica1_slot
    # -R создаёт standby.signal и primary_conninfo в postgresql.auto.conf
    chmod 0700 "$PGDATA"
    echo ">>> Базовая копия готова"
fi

echo ">>> Запускаю реплику (hot standby)"
# cluster_name используется как application_name при подключении к primary —
# по нему primary узнаёт реплику для синхронной репликации.
# max_connections на реплике должен быть НЕ меньше, чем на primary,
# иначе PostgreSQL ставит воспроизведение WAL на паузу (insufficient parameter settings)
exec postgres -c hot_standby=on -c cluster_name=replica1 -c max_connections="${PG_MAX_CONNECTIONS:-200}"
