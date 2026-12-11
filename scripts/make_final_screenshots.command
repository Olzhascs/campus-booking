#!/usr/bin/env bash
# Скриншоты объединённой системы (модули 1 + 2 + инфраструктура). macOS: двойной клик в Finder.
# После каждого шага скрипт ждёт сигнал (файл screenshots/.go_<имя>) или 2 минуты.
cd "$(dirname "$0")/.." || exit 1
BASE_URL="http://localhost:8080"
OUT="screenshots"
mkdir -p "$OUT"
rm -f "$OUT"/.ready_* "$OUT"/.go_*

shot() {
    touch "$OUT/.ready_$1"
    for _ in $(seq 1 240); do [ -f "$OUT/.go_$1" ] && break; sleep 0.5; done
    rm -f "$OUT/.go_$1" "$OUT/.ready_$1"
}
title() { clear; printf '\033[1;36m=== %s ===\033[0m\n\n' "$1"; }

if ! docker info >/dev/null 2>&1; then
    echo "Docker не запущен. Откройте Docker Desktop и запустите скрипт снова."
    read -r -p "Enter для выхода"; exit 1
fi

title "Сборка и запуск всей системы одной командой"
echo "$ docker compose up -d --build"
docker compose --progress plain up -d --build 2>&1 | tee "$OUT/compose_up_final.log"
echo; echo "Жду, пока nginx станет healthy..."
for _ in $(seq 1 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q nginx)" 2>/dev/null)" = "healthy" ] && break
    sleep 3
done

title "Все контейнеры запущены, миграции выполнены"
echo "$ docker compose ps"
docker compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}"
echo; echo "$ docker compose logs migrate"
docker compose logs migrate --no-log-prefix 2>&1 | grep -E "Таблицы|Seed|admin@|teacher@|student@|Миграции" | tail -8
echo; echo "$ curl $BASE_URL/api/info"
curl -s "$BASE_URL/api/info"; echo
shot "14_final_compose_ps"

title "Автотесты модулей 1 и 2 (в Docker, на отдельной БД campus_booking_test)"
echo "$ docker compose run --rm migrate python -m pytest tests/users tests/booking -v"
docker compose run --rm migrate python -m pytest tests/users tests/booking -v -p no:cacheprovider 2>&1 \
    | grep -E "PASSED|FAILED|ERROR|passed|failed" | sed -E 's/ +\[ *[0-9]+%\]//' > "$OUT/pytest_final.log"
echo "Модуль 1 (tests/users):   $(grep -c 'tests/users.*PASSED' "$OUT/pytest_final.log") passed, $(grep -cE 'tests/users.*(FAILED|ERROR)' "$OUT/pytest_final.log") failed"
echo "Модуль 2 (tests/booking): $(grep -c 'tests/booking.*PASSED' "$OUT/pytest_final.log") passed, $(grep -cE 'tests/booking.*(FAILED|ERROR)' "$OUT/pytest_final.log") failed"
echo
grep "tests/booking" "$OUT/pytest_final.log" | sed 's#tests/booking/##' | head -18
echo; tail -1 "$OUT/pytest_final.log"
shot "15_tests"

SHOT_DIR="$OUT" BASE_URL="$BASE_URL" bash scripts/demo_booking.sh

clear
echo "Готово. Скриншоты делает Claude. Swagger: $BASE_URL/docs"
read -r -p "Enter для выхода"
