# syntax=docker/dockerfile:1
# Образ края из релиза с конфигурацией NGINX из рабочего каталога: проверяет её без сборки
# кабинета. Собирает scripts/load/edge.sh; контекст — deploy/staging/nginx.
ARG EDGE_IMAGE
FROM ${EDGE_IMAGE}
USER 0
COPY nginx.conf /etc/nginx/nginx.conf
COPY templates/ /etc/nginx/templates/
COPY gorbusha/ /etc/nginx/gorbusha/
COPY --chmod=755 entrypoint/05-gorbusha-rendered-dir.sh /docker-entrypoint.d/
USER 101:101
