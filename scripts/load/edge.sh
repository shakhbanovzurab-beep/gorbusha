#!/usr/bin/env bash
# Край (NGINX) с лимитами production в отдельной сети: переживает ли он медленных клиентов.
# Настоящий край, сайт и API не участвуют; контейнеры и том этого прогона удаляются в конце.
#
#   scripts/load/edge.sh IMAGE up 40      40 незавершённых загрузок по 31 МБ
#   scripts/load/edge.sh IMAGE down 300   300 клиентов, которые не читают ответ в 1,9 МБ
#
# IMAGE — образ края из релиза (gorbusha-edge:<sha>); конфигурация берётся из рабочего каталога.
# LOAD_EDGE_CONFIG=image проверяет сам образ, LOAD_EDGE_MEMORY меняет лимит памяти (256m).
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
readonly ROOT NAME="gorbusha-load-edge" UPSTREAM="gorbusha-load-upstream"
readonly PYTHON="${ROOT}/backend/.venv/bin/python"

if [[ $# -ne 3 ]]; then
  sed -n '2,10p' "${BASH_SOURCE[0]}" >&2
  exit 2
fi
readonly IMAGE="$1" MODE="$2" CLIENTS="$3"
work="$(mktemp -d)"

cleanup() {
  docker rm -f "${NAME}" "${UPSTREAM}" >/dev/null 2>&1 || true
  docker volume rm "${NAME}-buffers" >/dev/null 2>&1 || true
  docker network rm "${NAME}" >/dev/null 2>&1 || true
  docker image rm "${NAME}:run" >/dev/null 2>&1 || true
  rm -rf "${work}"
}
trap cleanup EXIT

openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 -subj "/CN=edge.test" \
  -keyout "${work}/privkey.pem" -out "${work}/fullchain.pem" 2>/dev/null
chmod 755 "${work}" && chmod 644 "${work}"/*.pem

tested="${IMAGE}"
if [[ "${LOAD_EDGE_CONFIG:-tree}" == tree ]]; then
  tested="${NAME}:run"
  docker build --quiet --build-arg "EDGE_IMAGE=${IMAGE}" -f "${ROOT}/scripts/load/edge/Dockerfile" \
    -t "${tested}" "${ROOT}/deploy/staging/nginx" >/dev/null
fi

docker network create "${NAME}" >/dev/null
python_image="$(sed -n 's/^ARG PYTHON_IMAGE=//p' "${ROOT}/backend/Dockerfile" | head -1)"
docker run -d --name "${UPSTREAM}" --network "${NAME}" --memory 256m --read-only --cap-drop ALL \
  -v "${ROOT}/scripts/load/edge/upstream.py:/upstream.py:ro" "${python_image}" python -u /upstream.py >/dev/null
docker run -d --name "${NAME}" --network "${NAME}" --read-only --tmpfs /tmp \
  --memory "${LOAD_EDGE_MEMORY:-256m}" --cap-drop ALL --pids-limit 512 \
  --security-opt no-new-privileges:true --ulimit nofile=8192:8192 \
  -v "${NAME}-buffers:/var/cache/nginx" -v "${work}:/run/tls:ro" \
  -e GORBUSHA_SERVER_NAME=edge.test -e GORBUSHA_GRAFANA_SERVER_NAME=grafana.edge.test \
  -e GORBUSHA_TLS_CERTIFICATE=/run/tls/fullchain.pem -e GORBUSHA_TLS_CERTIFICATE_KEY=/run/tls/privkey.pem \
  -e GORBUSHA_API_UPSTREAM="${UPSTREAM}:8000" -e GORBUSHA_WS_UPSTREAM="${UPSTREAM}:8000" \
  -e GORBUSHA_CSP_STORAGE_ORIGINS= -e GORBUSHA_CSP_RTC_ORIGINS= -e GORBUSHA_TURN_SERVER_NAME= \
  -e GORBUSHA_RTC_SERVER_NAME= -e GORBUSHA_DOWNLOAD_ORIGIN=https://bucket.test \
  -e GORBUSHA_ROBOTS_TAG=noindex -e GORBUSHA_OTEL_TRACE=off "${tested}" >/dev/null
sleep 3

address="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "${NAME}")"
"${PYTHON}" -u "${ROOT}/scripts/load/edge/slow_clients.py" "${address}" "${MODE}" "${CLIENTS}"
identity="$(docker inspect -f '{{.Id}}' "${NAME}")"
peak="/sys/fs/cgroup/system.slice/docker-${identity}.scope/memory.peak"
[[ -r "${peak}" ]] && echo "peak memory with the page cache: $(($(cat "${peak}") / 1048576)) MB"
