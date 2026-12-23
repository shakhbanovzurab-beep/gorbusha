#!/bin/sh
# Поднимает PgBouncer плоскости, если он не работает, — после перезагрузки сервера или
# перезапуска Docker. Запускает юнит gorbusha-pgbouncer.service от пользователя deploy.
#
#   sh pgbouncer-start.sh /srv/gorbusha
#
# Политика restart его не всегда возвращает: 2026-12-23 после перезагрузки он остался в
# Exited (255), и платформа 11 минут была без базы. Контейнер создаётся заново: своих данных у
# PgBouncer нет, а новый контейнер не зависит от того, что помешало старому.
#
# Работающий PgBouncer не трогается: повторный запуск безопасен и не рвёт соединения.
set -eu
target="${1:?каталог staging, например /srv/gorbusha}"
wait_seconds=60

compose() {
  docker compose --project-directory "$target" -f "$target/compose.yaml" "$@"
}

if [ -n "$(compose ps --quiet --status running pgbouncer)" ]; then
  echo "плоскость: pgbouncer работает"
  exit 0
fi
compose up --detach --no-deps --force-recreate --pull never \
  --wait --wait-timeout "$wait_seconds" pgbouncer
echo "плоскость: pgbouncer пересоздан"
