#!/bin/sh
# Поднимает службы стека наблюдаемости, которые не работают, — после перезагрузки сервера или
# перезапуска Docker. Запускает юнит gorbusha-observability.service от пользователя deploy.
#
#   sh observability-start.sh /srv/gorbusha
#
# Настройки служб смонтированы из образа (compose.staging.yaml). Docker не переносит такое
# монтирование через перезапуск: контейнер падает на старте с «cannot access path …», и ни политика
# restart, ни `docker compose up` его не чинят — помогает только новый контейнер. Данные лежат в томах
# и на своих файловых системах, поэтому пересоздание их не теряет.
#
# Работающие службы не трогаются: повторный запуск безопасен. Службы поднимаются по одной, чтобы
# на старте сервера не занять память плоскости; упавшая не мешает остальным, но код выхода — 1, и
# systemd повторит запуск.
set -u
target="${1:?каталог staging, например /srv/gorbusha}"
stack="$target/observability"
wait_seconds=180
# Порядок зависимостей: хранилища раньше тех, кто в них пишет и из них читает.
services="node-exporter nginx-exporter blackbox alertmanager loki tempo prometheus collector grafana"
failed=0

compose() {
  docker compose --project-directory "$stack" \
    -f "$stack/compose.yaml" -f "$stack/compose.staging.yaml" "$@"
}

for service in $services; do
  if [ -n "$(compose ps --quiet --status running "$service")" ]; then
    echo "наблюдаемость: $service работает"
    continue
  fi
  if compose up --detach --no-deps --force-recreate --pull never \
    --wait --wait-timeout "$wait_seconds" "$service"; then
    echo "наблюдаемость: $service пересоздан"
  else
    echo "наблюдаемость: $service не поднялся" >&2
    failed=1
  fi
done
exit "$failed"
