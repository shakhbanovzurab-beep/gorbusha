#!/bin/sh
# Корень образа только для чтения: шаблоны подставляются в tmpfs /tmp (NGINX_ENVSUBST_OUTPUT_DIR).
set -eu
mkdir -p "${NGINX_ENVSUBST_OUTPUT_DIR:?}"

# Буферы тел и ответов — в томе на диске, чтобы не занимать память контейнера. Без тома (образ под
# прежним Compose) edge остаётся на tmpfs, как раньше, и говорит об этом.
buffers=/var/cache/nginx
if [ -w "$buffers" ]; then
  # Файлы прошлого процесса: после аварийной остановки их некому удалить.
  rm -rf "${buffers:?}/proxy" "${buffers:?}/client"
  ln -sfn "$buffers" "$NGINX_ENVSUBST_OUTPUT_DIR/buffers"
else
  echo "05-gorbusha-rendered-dir.sh: $buffers недоступен для записи, буферы остаются в tmpfs" >&2
  mkdir -p "$NGINX_ENVSUBST_OUTPUT_DIR/buffers"
fi
