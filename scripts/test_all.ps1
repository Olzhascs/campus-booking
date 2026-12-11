# Демонстрационный тест инфраструктуры для Windows (PowerShell).
# Запуск из корня проекта:  powershell -ExecutionPolicy Bypass -File scripts\test_all.ps1
$BaseUrl = if ($env:BASE_URL) { $env:BASE_URL } else { "http://localhost:8080" }
$N = 30

function Line($t) { Write-Host "`n==================== $t ====================" -ForegroundColor Cyan }

function Distribution {
    $dist = @{}; $ok = 0; $fail = 0
    for ($i = 0; $i -lt $N; $i++) {
        try {
            $r = Invoke-RestMethod -Uri "$BaseUrl/api/info" -TimeoutSec 5
            $dist[$r.instance] = 1 + [int]$dist[$r.instance]; $ok++
        } catch { $fail++ }
    }
    $dist.GetEnumerator() | Sort-Object Name | ForEach-Object { "  {0,-10} {1,3} запросов" -f $_.Name, $_.Value }
    "  успешно: $ok, ошибок: $fail"
}

Line "1. Состояние контейнеров"
docker compose ps

Line "2. Health check через Nginx"
Invoke-RestMethod "$BaseUrl/health" | ConvertTo-Json -Depth 5

Line "3. Балансировка нагрузки ($N запросов)"
Distribution

Line "4. Отказ одного экземпляра: останавливаю backend2"
docker compose stop backend2
Start-Sleep 2
Distribution
"  -> запросы продолжают обслуживаться backend-1 и backend-3"

Line "5. Восстановление: запускаю backend2"
docker compose start backend2
"  жду healthcheck..."
for ($i = 0; $i -lt 30; $i++) {
    $id = docker compose ps -q backend2
    if ((docker inspect -f '{{.State.Health.Status}}' $id) -eq "healthy") { break }
    Start-Sleep 2
}
Distribution

Line "6. Репликация PostgreSQL"
$mark = "check-" + [DateTimeOffset]::Now.ToUnixTimeSeconds()
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c "CREATE TABLE IF NOT EXISTS repl_check(id serial PRIMARY KEY, marker text, created_at timestamptz DEFAULT now()); INSERT INTO repl_check(marker) VALUES ('$mark');" | Out-Null
Start-Sleep 1
"  Запись на PRIMARY: '$mark'. Читаю с REPLICA:"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c "SELECT id, marker, created_at FROM repl_check WHERE marker = '$mark';"
"  Попытка записи в REPLICA (должна быть ошибка read-only):"
docker compose exec -T postgres-replica psql -U campus -d campus_booking -c "INSERT INTO repl_check(marker) VALUES ('x');" 2>&1
"  Статус репликации на primary:"
docker compose exec -T postgres-primary psql -U campus -d campus_booking -c "SELECT application_name, state, sync_state, pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn) AS lag_bytes FROM pg_stat_replication;"

Line "7. Redis: общее состояние для всех экземпляров"
docker compose exec -T redis redis-cli MGET requests:backend-1 requests:backend-2 requests:backend-3 requests:total

Line "8. Отказ Redis (система деградирует, но работает)"
docker compose stop redis
try { Invoke-RestMethod "$BaseUrl/health" | ConvertTo-Json -Depth 5 } catch { $_.Exception.Message }
docker compose start redis

"`nГотово."
