#!/bin/sh
# Проверка конфигурации стека наблюдаемости (F5, задача CI «Observability»): каждый компонент
# проверяет свой файл сам, правила Prometheus проверяет и тестирует promtool, правила Loki — сам Loki:
# у него нет команды проверки правил, поэтому он запускается с ними и отвечает, сколько загрузил.
#
#   deploy/observability/checks/validate-configs.sh     # из корня репозитория, нужен Docker
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)

collector=otel/opentelemetry-collector-contrib:0.162.0
loki=grafana/loki:3.7.8
tempo=grafana/tempo:3.1.0
prometheus=prom/prometheus:v3.15.0
blackbox=prom/blackbox-exporter:v0.28.0
alertmanager=prom/alertmanager:v0.34.1

echo "== коллектор"
docker run --rm -e GORBUSHA_LOG_PROJECTS='^check$' --tmpfs /var/lib/otelcol/file_storage \
  -v "$root/collector/config.yaml:/etc/otelcol/config.yaml:ro" \
  "$collector" validate --config=/etc/otelcol/config.yaml

echo "== Loki"
docker run --rm -v "$root/loki/loki.yaml:/etc/loki/loki.yaml:ro" \
  "$loki" -config.file=/etc/loki/loki.yaml -verify-config

echo "== Tempo"
docker run --rm -v "$root/tempo/tempo.yaml:/etc/tempo/tempo.yaml:ro" \
  "$tempo" -config.file=/etc/tempo/tempo.yaml -config.verify=true

echo "== blackbox"
docker run --rm --user 65534:65534 -v "$root/blackbox/blackbox.yml:/etc/blackbox/blackbox.yml:ro" \
  "$blackbox" --config.file=/etc/blackbox/blackbox.yml --config.check

echo "== Prometheus: конфигурация, правила, тесты правил"
docker run --rm -e GORBUSHA_ENVIRONMENT=check -v "$root/prometheus:/etc/prometheus:ro" \
  --entrypoint promtool "$prometheus" check config /etc/prometheus/prometheus.yml
docker run --rm -v "$root/prometheus/rules:/rules:ro" -w /rules --entrypoint sh "$prometheus" -c \
  'promtool check rules *.yml generated/*.recording.json generated/*.alerts.json \
   && promtool test rules tests/*.yml generated/*.test.json'

echo "== Alertmanager: конфигурация с доставкой и без, маршруты по классам"
secrets=$(mktemp -d)
printf '123:check' > "$secrets/telegram-bot-token"
printf '%s' '-100' > "$secrets/telegram-chat-id"
printf '%s' 'https://heartbeat.invalid/ping' > "$secrets/heartbeat-url"
chmod 0755 "$secrets" && chmod 0644 "$secrets"/*
am() {
  docker run --rm --tmpfs /tmp -e GRAFANA_ROOT_URL=https://grafana.invalid \
    -e GORBUSHA_RUNBOOK_URL=https://runbook.invalid "$@" \
    -v "$root/alertmanager:/etc/alertmanager/gorbusha:ro" --entrypoint sh "$alertmanager" -c \
    'sh /etc/alertmanager/gorbusha/start.sh --render-only 2>/dev/null && cd /tmp/alertmanager &&
     amtool check-config alertmanager.yml &&
     amtool config routes test --config.file=alertmanager.yml --verify.receivers="$PAGE" severity=page alertname=Check &&
     amtool config routes test --config.file=alertmanager.yml --verify.receivers="$TICKET" severity=ticket alertname=Check &&
     amtool config routes test --config.file=alertmanager.yml --verify.receivers="$NOTICE" severity=notice kind=check &&
     amtool config routes test --config.file=alertmanager.yml --verify.receivers="$BEAT" alertname=Watchdog severity=heartbeat'
}
am -v "$secrets:/run/gorbusha-alertmanager:ro" -e PAGE=telegram-page -e TICKET=telegram-ticket \
  -e NOTICE=telegram-notice -e BEAT=heartbeat
am -e PAGE=blackhole-page -e TICKET=blackhole-ticket -e NOTICE=blackhole-notice -e BEAT=blackhole
rm -rf "$secrets"

echo "== runbook: у каждого оповещения есть свой раздел"
runbook="$root/../../docs/runbooks/alerts.md"
missing=$(grep -rhoE 'alerts\.md#[a-z0-9-]+' "$root/prometheus/rules" "$root/loki/rules" \
  | sed 's/.*#//' | sort -u | while read -r anchor; do
      grep -q "<a id=\"$anchor\"></a>" "$runbook" || echo "$anchor"
    done)
if [ -n "$missing" ]; then
  echo "в docs/runbooks/alerts.md нет разделов: $missing"
  exit 1
fi

echo "== Loki: правила ruler"
expected=$(grep -c '^ *- alert:' "$root"/loki/rules/*.yml | awk -F: '{ sum += $NF } END { print sum }')
name="gorbusha-loki-rules-check-$$"
docker run -d --name "$name" --tmpfs /loki:uid=10001,gid=10001 --tmpfs /tmp \
  -v "$root/loki/loki.yaml:/etc/loki/loki.yaml:ro" -v "$root/loki/rules:/etc/loki/rules/fake:ro" \
  "$loki" -config.file=/etc/loki/loki.yaml >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
loaded=0
for _ in $(seq 1 60); do
  loaded=$(docker run --rm --network "container:$name" --entrypoint wget "$prometheus" -qO- \
    http://127.0.0.1:3100/loki/api/v1/rules 2>/dev/null | grep -c '^ *- alert:' || true)
  [ "$loaded" -ge "$expected" ] && break
  sleep 2
done
if [ "$loaded" -ne "$expected" ]; then
  echo "Loki загрузил правил: $loaded из $expected"
  docker logs "$name" 2>&1 | grep -iE 'rule|error' | tail -20
  exit 1
fi
echo "Loki загрузил правил: $loaded из $expected"

echo "== staging: образ конфигурации и подмена файлов (F5-D6)"
image="gorbusha-observability:check-$$"
docker build -q -t "$image" "$root" >/dev/null
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; docker image rm "$image" >/dev/null 2>&1 || true' EXIT
staging=$(GORBUSHA_OBSERVABILITY_IMAGE="$image" docker compose -f "$root/compose.yaml" \
  -f "$root/compose.staging.yaml" config)
# Ни один файл стека не монтируется с диска: всё — из образа конфигурации коммита.
if printf '%s\n' "$staging" | grep -q "source: $root/"; then
  echo "на staging с диска монтируются файлы репозитория:"
  printf '%s\n' "$staging" | grep "source: $root/"
  exit 1
fi
for subpath in $(printf '%s\n' "$staging" | sed -n 's/^ *subpath: //p' | sort -u); do
  docker run --rm --network none --mount "type=image,source=$image,target=/c,image-subpath=$subpath" \
    busybox:1.37.0 true || { echo "в образе конфигурации нет $subpath"; exit 1; }
done
echo "конфигурация стека в порядке"
