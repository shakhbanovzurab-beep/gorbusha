#!/bin/sh
# Необязательные серверы edge: блок Grafana — только при заданном GORBUSHA_GRAFANA_SERVER_NAME
# (staging), сигнализация и TURN LiveKit — при заданных своих именах; иначе подставленный файл
# удаляется до старта NGINX. Запускается после подстановки
# шаблонов (20-envsubst-on-templates.sh образа).
set -eu
if [ -z "${GORBUSHA_GRAFANA_SERVER_NAME:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/conf.d/grafana.conf"
fi
# Сигнализация LiveKit на своём имени (meetings A15) — только при заданном имени.
if [ -z "${GORBUSHA_RTC_SERVER_NAME:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/conf.d/rtc.conf"
fi
# TURN/TLS LiveKit за 443 (meetings A14) — только при заданном имени TURN.
if [ -z "${GORBUSHA_TURN_SERVER_NAME:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/stream-routes/turn.map" "${NGINX_ENVSUBST_OUTPUT_DIR:?}/stream/turn.conf"
fi
# LiveKit по пути /rtc — только у single-host выкладки; отдельный rtc.* остаётся выше.
if [ -z "${GORBUSHA_RTC_PATH:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/gorbusha/rtc-path.conf"
fi
# Бакетный S3-эндпоинт за edge — только у single-host выкладки; у внешнего S3 он не нужен.
if [ -z "${GORBUSHA_S3_PROXY:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/gorbusha/buckets.conf"
fi
# Скачивание через edge (FL-D9) — только когда задан бакет.
if [ -z "${GORBUSHA_DOWNLOAD_ORIGIN:-}" ]; then
  rm -f "${NGINX_ENVSUBST_OUTPUT_DIR:?}/gorbusha/downloads.conf" \
    "${NGINX_ENVSUBST_OUTPUT_DIR:?}/gorbusha/uploads.conf" \
    "${NGINX_ENVSUBST_OUTPUT_DIR:?}/conf.d/downloads-upstream.conf"
fi
