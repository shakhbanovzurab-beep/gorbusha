#!/bin/sh
# Старт часового Valkey (ADR 0126). Трое следят за основным: двое согласных объявляют его
# пропавшим и повышают реплику. Настройки пишутся заново при каждом старте, а то, что часовой
# узнал сам (кто основной, эпохи, соседи, свой id), переносится из прежнего файла.
set -eu
: "${NODE_ADDRESS:?адрес часового не задан}" "${INITIAL_PRIMARY:?первый основной не задан}"
: "${VALKEY_SENTINEL_PASSWORD:?пароль часовых не задан}"
state=/data/sentinel.conf
umask 077

monitor="$(grep -E '^sentinel monitor gorbusha ' "$state" 2>/dev/null | tail -n 1 || true)"
learned="$(grep -E '^sentinel (myid|config-epoch|leader-epoch|current-epoch|known-replica|known-sentinel) ' \
  "$state" 2>/dev/null || true)"

{
  cat <<CONF
port 26379
dir /data
aclfile /run/gorbusha-acl/users.acl
sentinel announce-ip $NODE_ADDRESS
sentinel sentinel-user sentinel
sentinel sentinel-pass $VALKEY_SENTINEL_PASSWORD
${monitor:-sentinel monitor gorbusha $INITIAL_PRIMARY 6379 2}
sentinel auth-user gorbusha sentinel
sentinel auth-pass gorbusha $VALKEY_SENTINEL_PASSWORD
sentinel down-after-milliseconds gorbusha 5000
sentinel failover-timeout gorbusha 30000
sentinel parallel-syncs gorbusha 1
CONF
  [ -z "$learned" ] || printf '%s\n' "$learned"
} >"$state.next"
mv "$state.next" "$state"
unset VALKEY_SENTINEL_PASSWORD
exec valkey-sentinel "$state"
