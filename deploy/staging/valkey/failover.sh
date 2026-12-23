#!/bin/sh
# Плановая смена основного узла Valkey (ADR 0126): реплика становится основным, прежний — её
# репликой. Запускается в контейнере часового:
#
#   docker compose exec valkey-sentinel-1 sh /etc/gorbusha-valkey/failover.sh
#
# Смена согласованная (COORDINATED): основной перестаёт принимать записи, дожидается, пока реплика
# получит все, и только тогда уступает место. Обычная смена повышает реплику сразу, а прежний основной
# ещё несколько секунд принимает записи, которые затем стирает.
#
# Пароль часовых контейнер получает из secrets/valkey-sentinel.env. Печатает прежний и новый адрес.
set -eu
: "${VALKEY_SENTINEL_PASSWORD:?пароль часовых не задан}"
ask() { VALKEYCLI_AUTH="$VALKEY_SENTINEL_PASSWORD" valkey-cli -p 26379 --user sentinel --no-auth-warning "$@"; }
primary() { ask sentinel get-primary-addr-by-name gorbusha | head -n 1; }

before="$(primary)"
answer="$(ask sentinel failover gorbusha coordinated)"
[ "$answer" = OK ] || { echo "часовой отказал: $answer" >&2; exit 1; }
waited=0
while [ "$(primary)" = "$before" ]; do
  [ "$waited" -lt 30 ] || { echo "за 30 с основной не сменился: $before" >&2; exit 1; }
  sleep 1
  waited=$((waited + 1))
done
echo "основной: $before → $(primary)"
