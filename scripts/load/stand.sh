#!/usr/bin/env bash
# Нагрузочный стенд: отдельная база и отдельные номера баз Valkey в локальном окружении
# (compose.dev.yaml) и роли бэкенда с лимитами памяти и процессора production.
# Production не участвует: адреса берутся только из локального compose.
#
#   scripts/load/stand.sh up       создать базу gorbusha_load, мигрировать и заполнить
#   scripts/load/stand.sh api      запустить api на 127.0.0.1:18080 (Ctrl+C останавливает)
#   scripts/load/stand.sh workers QUEUE | scheduler
#   scripts/load/stand.sh leo …    нагрузка ходами Leo (leo_load.py); роли запускаются с
#                                  LOAD_MODEL_URL — адресом двойника модели (leo_model.py)
#   scripts/load/stand.sh run …    любая команда бэкенда на базе стенда, например
#                                  «run agent eval --scripted»
#   scripts/load/stand.sh pooler   PgBouncer с пулом production перед прокси отказов (failures.py),
#                                  на 127.0.0.1:26432; для ролей — LOAD_PGBOUNCER_PORT=26432
#   scripts/load/stand.sh check    инварианты торговли в базе стенда (invariants.sql)
#   scripts/load/stand.sh psql …   psql к базе стенда от суперпользователя
#   scripts/load/stand.sh down     удалить базу стенда и его ключи в Valkey
#
# Размер данных: LOAD_STORES, LOAD_PRODUCTS, LOAD_VENDORS, LOAD_ORDERS, LOAD_SALES.
# LOAD_PGBOUNCER_PORT, LOAD_VALKEY_PORT, LOAD_REDIS_CACHE_PORT ведут роль через прокси отказов (failures.py).
# LOAD_VALKEY_STAND — каталог стенда отказов Valkey (valkey/stand.sh): роль ищет основной узел через его часовых.
# BACKEND_DIR указывает другой каталог бэкенда: так сравнивают две версии на одних данных.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly ROOT DATABASE="gorbusha_load" POSTGRES="gorbusha-local-postgres-1"
readonly BACKEND_DIR="${BACKEND_DIR:-${ROOT}/backend}"
readonly MEMORY="${LOAD_MEMORY:-384M}" CPU="${LOAD_CPU:-100%}"

database() { docker exec -i "${POSTGRES}" psql --no-psqlrc -v ON_ERROR_STOP=1 -U postgres "$@"; }

environment() {
  set -a
  # shellcheck disable=SC1091
  source "${ROOT}/.env.example"
  # Локальные пароли и порты — как у Compose: значения LOCAL_* из .env важнее примера.
  # Остальное из .env стенду не нужно: там могут быть настоящие ключи провайдеров.
  if [[ -f "${ROOT}/.env" ]]; then
    # shellcheck disable=SC1090
    source <(grep -E '^LOCAL_[A-Z0-9_]+=' "${ROOT}/.env")
  fi
  S3_ACCESS_KEY_ID="${LOCAL_S3_ACCESS_KEY_ID}" S3_SECRET_ACCESS_KEY="${LOCAL_S3_SECRET_ACCESS_KEY}"
  QDRANT_API_KEY="${LOCAL_QDRANT_API_KEY}"
  DATABASE_URL="postgresql://gorbusha_app:${LOCAL_APP_PASSWORD}@127.0.0.1:${LOAD_PGBOUNCER_PORT:-${LOCAL_PGBOUNCER_PORT}}/${DATABASE}"
  MIGRATION_DATABASE_URL="postgresql://gorbusha_migrator:${LOCAL_MIGRATOR_PASSWORD}@127.0.0.1:${LOCAL_POSTGRES_PORT}/${DATABASE}"
  VALKEY_URL="redis://:${LOCAL_VALKEY_PASSWORD}@127.0.0.1:${LOAD_VALKEY_PORT:-${LOCAL_VALKEY_PORT}}/9"
  if [[ -n "${LOAD_VALKEY_STAND:-}" ]]; then
    VALKEY_SENTINEL_URLS="$(<"${LOAD_VALKEY_STAND}/sentinel-urls")"
    # Имя и пароль — те же; хост и порт при часовых не используются.
    VALKEY_URL="${VALKEY_SENTINEL_URLS%%@*}@127.0.0.1:1/0"
  fi
  REDIS_CACHE_URL="redis://:${LOCAL_REDIS_CACHE_PASSWORD}@127.0.0.1:${LOAD_REDIS_CACHE_PORT:-${LOCAL_REDIS_CACHE_PORT}}/9"
  HTTP_PORT="${LOAD_HTTP_PORT:-18080}"
  OPS_PORT="${LOAD_OPS_PORT:-19180}"
  LOG_LEVEL="${LOAD_LOG_LEVEL:-WARNING}"
  # Модель стенда — только двойник на loopback: настоящий ключ сюда не попадает.
  if [[ -n "${LOAD_MODEL_URL:-}" ]]; then
    OPENROUTER_BASE_URL="${LOAD_MODEL_URL}" OPENROUTER_API_KEY="load-stand"
  fi
  set +a
}

role() {
  environment
  cd "${BACKEND_DIR}"
  # Код берётся из BACKEND_DIR, зависимости — из окружения рабочего каталога.
  export PYTHONPATH="${BACKEND_DIR}/src"
  exec systemd-run --scope --quiet --collect \
    -p "MemoryMax=${MEMORY}" -p MemorySwapMax=0 -p "CPUQuota=${CPU}" \
    "${ROOT}/backend/.venv/bin/python" -c "from gorbusha.entrypoints.cli import main; raise SystemExit(main())" "$@"
}

# Клиент ходов читает строки ходов и счётчики базы от суперпользователя локального сервера.
leo() {
  environment
  export LOAD_ADMIN_URL="postgresql://postgres:${LOCAL_POSTGRES_PASSWORD}@127.0.0.1:${LOCAL_POSTGRES_PORT}/${DATABASE}"
  cd "${BACKEND_DIR}"
  PYTHONPATH="${BACKEND_DIR}/src" exec "${ROOT}/backend/.venv/bin/python" "${ROOT}/scripts/load/leo_load.py" "$@"
}

# Настройки пула — из конфигурации production; без TLS: обе стороны на loopback.
pooler() {
  environment
  local config image
  config="$(mktemp -d)"
  trap 'rm -rf "${config}"' EXIT
  grep -v '_tls_' "${ROOT}/deploy/staging/pgbouncer/pgbouncer.ini" \
    | sed -e 's/^listen_addr = .*/listen_addr = 127.0.0.1/' -e 's/^listen_port = .*/listen_port = 26432/' \
      -e 's#^%include .*#%include /etc/pgbouncer/databases.ini#' > "${config}/pgbouncer.ini"
  printf '[databases]\n%s = host=127.0.0.1 port=%s dbname=%s\n' \
    "${DATABASE}" "${LOAD_POSTGRES_PORT:-25433}" "${DATABASE}" > "${config}/databases.ini"
  chmod -R a+rX "${config}"
  image="$(sed -n 's/^ *image: \(edoburu\/pgbouncer:.*\)$/\1/p' "${ROOT}/deploy/staging/compose.yaml" | head -1)"
  docker run --rm --name gorbusha-load-pooler --network host --memory 64m \
    --read-only --tmpfs /run/pgbouncer:uid=70,gid=70,mode=0700 \
    -e PGBOUNCER_APP_USER=gorbusha_app -e PGBOUNCER_APP_PASSWORD="${LOCAL_APP_PASSWORD}" \
    -v "${config}:/etc/pgbouncer:ro" -v "${ROOT}/deploy/local/pgbouncer/start.sh:/start.sh:ro" \
    --entrypoint /bin/sh "${image}" /start.sh
}

up() {
  database -d postgres -c "CREATE DATABASE ${DATABASE} OWNER gorbusha_migrator" \
    -c "COMMENT ON DATABASE ${DATABASE} IS 'Gorbusha load stand (scripts/load)'" \
    -c "REVOKE ALL ON DATABASE ${DATABASE} FROM PUBLIC" \
    -c "GRANT CONNECT, TEMPORARY ON DATABASE ${DATABASE} TO gorbusha_app"
  database -d "${DATABASE}" -c "CREATE EXTENSION vector"
  (environment && cd "${BACKEND_DIR}" && "${ROOT}/backend/.venv/bin/python" -c "from gorbusha.entrypoints.cli import main; raise SystemExit(main())" migrate upgrade)
  database -d "${DATABASE}" \
    -v stores="${LOAD_STORES:-200}" -v products="${LOAD_PRODUCTS:-3000}" \
    -v vendors="${LOAD_VENDORS:-3}" -v orders="${LOAD_ORDERS:-40000}" \
    -v sales="${LOAD_SALES:-20000}" < "${ROOT}/scripts/load/seed.sql"
}

down() {
  database -d postgres -c "DROP DATABASE IF EXISTS ${DATABASE} WITH (FORCE)"
  local service
  for service in valkey redis-cache; do
    docker exec "gorbusha-local-${service}-1" valkey-cli -n 9 FLUSHDB
  done
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  api) role api ;;
  scheduler) role scheduler ;;
  workers) role workers --queue "${2:?очередь не указана}" ;;
  leo) shift; leo "$@" ;;
  run) shift; role "$@" ;;
  pooler) pooler ;;
  check) database -d "${DATABASE}" < "${ROOT}/scripts/load/invariants.sql" ;;
  psql) shift; database -d "${DATABASE}" "$@" ;;
  *) sed -n '2,22p' "${BASH_SOURCE[0]}" >&2; exit 2 ;;
esac
