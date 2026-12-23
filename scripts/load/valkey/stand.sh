#!/usr/bin/env bash
# Стенд отказов Valkey (ADR 0126): два узла и трое часовых с настройками staging в своей сети.
#
#   scripts/load/valkey/stand.sh up      поднять с нуля и дождаться, пока часовые увидят друг друга
#   scripts/load/valkey/stand.sh test    все отказы по очереди (около пяти минут)
#   scripts/load/valkey/stand.sh down    убрать контейнеры, тома и каталог стенда
#
# Пароли стенда создаются при up и живут только в его каталоге.
set -euo pipefail

root="$(cd "$(dirname "$0")/../../.." && pwd)"
folder="${VALKEY_STAND_DIR:-${TMPDIR:-/tmp}/gorbusha-valkey-stand}"
services=(disks valkey valkey-2 valkey-sentinel-1 valkey-sentinel-2 valkey-sentinel-3)

compose() {
  # Обязательные переменные плоскости стенду не нужны: их службы он не запускает.
  GORBUSHA_BACKEND_IMAGE=- GORBUSHA_EDGE_IMAGE=- GORBUSHA_SERVER_NAME=- GORBUSHA_DOWNLOAD_ORIGIN=- \
    DATABASE_HOST=- DATABASE_PRIVATE_ADDRESS=- \
    docker compose --project-directory "$folder" -f "$root/deploy/staging/compose.yaml" \
    -f "$root/scripts/load/valkey/compose.stand.yaml" "$@"
}

case "${1:-}" in
  up)
    # Пароли каждый раз новые: узлы, оставшиеся с прежнего раза, их не знают.
    compose down --volumes --remove-orphans 2>/dev/null
    install -d -m 755 "$folder/secrets" "$folder/deploy"
    rm -rf "$folder/deploy/valkey"
    cp -r "$root/deploy/staging/valkey" "$folder/deploy/valkey"
    python3 "$root/scripts/load/valkey/stand_files.py" "$folder"
    compose up --detach --no-deps --wait --wait-timeout 60 "${services[@]}"
    ;;
  test)
    cd "$root/backend"
    exec uv run python "$root/scripts/load/valkey/failures.py" "$folder" "${@:2}"
    ;;
  down)
    compose down --volumes --remove-orphans
    rm -rf "$folder"
    ;;
  *)
    echo "usage: stand.sh up|test|down" >&2
    exit 2
    ;;
esac
