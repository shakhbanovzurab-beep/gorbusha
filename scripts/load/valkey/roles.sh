#!/usr/bin/env bash
# Отказ основного узла Valkey под нагрузкой на настоящих ролях бэкенда: люди торгуют, узел падает
# и возвращается репликой. Проверка сверяет ответы api, сколько планировщик не ставил задачи и
# обработал ли воркер каждое событие.
#
#   scripts/load/stand.sh up; scripts/load/valkey/stand.sh up
#   scripts/load/valkey/roles.sh        около двух минут; код 0 — все события обработаны
#
# Ролям нужно около 1,2 ГБ свободной памяти: каждая работает с лимитом production и без подкачки.
set -euo pipefail

root="$(cd "$(dirname "$0")/../../.." && pwd)"
LOAD_VALKEY_STAND="${VALKEY_STAND_DIR:-${TMPDIR:-/tmp}/gorbusha-valkey-stand}"
export LOAD_VALKEY_STAND
logs="$(mktemp -d)"
pids=()

stop() {
  kill "${pids[@]}" 2>/dev/null || true
  wait || true
}
trap stop EXIT

start() { # <порт метрик> <роль…>
  local port="$1"
  shift
  LOAD_OPS_PORT="$port" "$root/scripts/load/stand.sh" "$@" >"$logs/$port.log" 2>&1 &
  pids+=("$!")
}

metric() { # <порт> <начало строки метрики> → сумма значений
  curl --silent --max-time 2 "http://127.0.0.1:$1/metrics" \
    | awk -v name="$2" 'index($0, name) == 1 { sum += $NF } END { printf "%d", sum }'
}

query() { "$root/scripts/load/stand.sh" psql -Atc "$1"; }

# Пароль часовых контейнер получает из своего файла окружения.
primary() {
  local address
  # shellcheck disable=SC2016
  address="$(docker exec gorbusha-valkey-stand-valkey-sentinel-1-1 sh -c 'VALKEYCLI_AUTH="$VALKEY_SENTINEL_PASSWORD" \
    valkey-cli -p 26379 --user sentinel --no-auth-warning sentinel get-primary-addr-by-name gorbusha' | head -n 1)"
  [[ "$address" == 172.30.43.10 ]] && echo valkey || echo valkey-2
}

state() { # <когда>
  echo "$1: основной $(primary), отвечает $(metric 19181 'gorbusha_valkey_up{server="valkey"}')," \
    "часовых $(metric 19181 gorbusha_valkey_sentinels_answering)," \
    "реплик $(metric 19181 'gorbusha_valkey_replicas_online{server="valkey"}')," \
    "отказов поставить задачу: api $(metric 19180 gorbusha_task_send_failures_total)," \
    "планировщик $(metric 19181 gorbusha_task_send_failures_total)"
}

ready() {
  for _ in $(seq 60); do
    [[ "$(metric 19181 gorbusha_valkey_up)" == 2 ]] \
      && curl --silent --fail --max-time 2 http://127.0.0.1:18080/v1/health >/dev/null && return 0
    sleep 1
  done
  echo "роли не поднялись, журналы: $logs" >&2
  return 1
}

# Событие потеряно, если его не отправили или если его не обработал подписчик, который обработал
# другие события того же вида. У нового заказа подписчики есть всегда: ни одного — воркер не работал.
unfinished() {
  query "WITH handled AS (
           SELECT m.event_type, m.published_at, count(p.event_id) AS times
           FROM outbox_messages m LEFT JOIN processed_events p ON p.event_id = m.id
           WHERE m.occurred_at >= '$began' GROUP BY m.id)
         SELECT count(*) FROM (
           SELECT event_type, published_at, times, max(times) OVER (PARTITION BY event_type) AS expected
           FROM handled) events
         WHERE published_at IS NULL OR times < expected
           OR (event_type = 'orders.order.created' AND times = 0)"
}

start 19180 api
start 19181 scheduler
start 19182 workers critical
start 19183 workers default
ready

began="$(query 'SELECT now()')"
state "до отказа"
(cd "$root/backend" && uv run python "$root/scripts/load/commerce_load.py" --scenario trade --steps 5:15,5:15,5:15) &
load="$!"
sleep 18
broken="$(primary)"
docker kill "gorbusha-valkey-stand-$broken-1" >/dev/null
sleep 15
state "через 15 с после смерти $broken"
docker start "gorbusha-valkey-stand-$broken-1" >/dev/null
wait "$load"

for pid in "${pids[@]}"; do
  kill -0 "$pid" 2>/dev/null || { echo "роль не дожила до конца прогона, журналы: $logs" >&2; exit 1; }
done

left=1
for _ in $(seq 60); do
  left="$(unfinished)"
  [[ "$left" == 0 ]] && break
  sleep 1
done
sleep 15 # замер серверов раз в 15 с
state "после возвращения узла"
echo "событий за прогон $(query "SELECT count(*) FROM outbox_messages WHERE occurred_at >= '$began'"), обработок $(query "SELECT count(*) FROM processed_events p JOIN outbox_messages m ON m.id = p.event_id WHERE m.occurred_at >= '$began'"), не обработано $left"
[[ "$left" == 0 ]]
