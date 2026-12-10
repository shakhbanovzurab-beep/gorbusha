#!/usr/bin/env bash
# Первичная настройка локального сервера PostgreSQL, заменяющего управляемую БД
# одного дома (RU или EU) — target architecture §4.1, §6, §7.
#
# Запускается официальным entrypoint образа один раз, на пустом томе, от имени
# суперпользователя. Повторно не выполняется: чтобы применить изменения, нужен
# сброс окружения (`scripts/local-env.sh reset`).
#
# Создаёт то, что на управляемом сервере делает провайдер или администратор:
#   - роль миграций `gorbusha_migrator` — владелец баз и схемы, без SUPERUSER и
#     BYPASSRLS, ходит в PostgreSQL напрямую;
#   - роль приложения `gorbusha_app` — без SUPERUSER и BYPASSRLS, ходит через
#     PgBouncer; под ней RLS действует по-настоящему (§7);
#   - роль обходов `gorbusha_sweeper` — без входа; роль приложения переключается на неё
#     внутри транзакции воркера или планировщика (`SET ROLE`), но не наследует её
#     права: политики RLS «для обходов» к обычным запросам не применяются (ADR 0053);
#   - базу дома `gorbusha` и подготовленные тестовые базы `gorbusha_test_<N>`
#     для параллельных прогонов (CLAUDE.md, «Test database»);
#   - расширение `vector` в каждой базе: оно не trusted, и роль миграций создать
#     его не может.
# Права на таблицы роли приложения выдают миграции, а не этот скрипт.
set -Eeuo pipefail

readonly MIGRATOR_ROLE="gorbusha_migrator"
readonly APP_ROLE="gorbusha_app"
readonly SWEEPER_ROLE="gorbusha_sweeper"
readonly HOME_DATABASE="gorbusha"
readonly TEST_DATABASE_PREFIX="gorbusha_test_"
readonly MAX_TEST_DATABASES=64

: "${POSTGRES_USER:?POSTGRES_USER не задан}"
: "${GORBUSHA_HOME:?GORBUSHA_HOME не задан: ожидается ru или eu}"
: "${GORBUSHA_MIGRATOR_PASSWORD:?GORBUSHA_MIGRATOR_PASSWORD не задан}"
: "${GORBUSHA_APP_PASSWORD:?GORBUSHA_APP_PASSWORD не задан}"
: "${GORBUSHA_TEST_DATABASE_COUNT:?GORBUSHA_TEST_DATABASE_COUNT не задан}"

case "${GORBUSHA_HOME}" in
  ru)
    home_label="Russian home"
    home_description="Russian home"
    ;;
  eu)
    home_label="EU home"
    home_description="EU home; also holds the directory"
    ;;
  *)
    echo "init-home: неизвестный дом '${GORBUSHA_HOME}', ожидается ru или eu" >&2
    exit 1
    ;;
esac

if ! [[ "${GORBUSHA_TEST_DATABASE_COUNT}" =~ ^[0-9]+$ ]] \
  || (( GORBUSHA_TEST_DATABASE_COUNT < 1 || GORBUSHA_TEST_DATABASE_COUNT > MAX_TEST_DATABASES )); then
  echo "init-home: GORBUSHA_TEST_DATABASE_COUNT должен быть целым от 1 до ${MAX_TEST_DATABASES}" >&2
  exit 1
fi

# Пароли и имена передаются переменными psql: подстановка `:'name'` экранирует
# значение, поэтому SQL не собирается конкатенацией строк.
run_sql() {
  local database="$1"
  shift
  psql --no-psqlrc --no-password --set=ON_ERROR_STOP=1 \
    --username="${POSTGRES_USER}" --dbname="${database}" "$@"
}

create_roles() {
  run_sql postgres \
    --set=migrator_role="${MIGRATOR_ROLE}" \
    --set=app_role="${APP_ROLE}" \
    --set=sweeper_role="${SWEEPER_ROLE}" \
    --set=migrator_password="${GORBUSHA_MIGRATOR_PASSWORD}" \
    --set=app_password="${GORBUSHA_APP_PASSWORD}" <<'SQL'
CREATE ROLE :"migrator_role" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'migrator_password';
CREATE ROLE :"app_role" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
  PASSWORD :'app_password';
CREATE ROLE :"sweeper_role" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
GRANT :"sweeper_role" TO :"app_role" WITH INHERIT FALSE, SET TRUE;
SQL
}

create_database() {
  local database="$1" description="$2"
  run_sql postgres \
    --set=database="${database}" \
    --set=description="${description}" \
    --set=migrator_role="${MIGRATOR_ROLE}" \
    --set=app_role="${APP_ROLE}" <<'SQL'
CREATE DATABASE :"database" OWNER :"migrator_role";
COMMENT ON DATABASE :"database" IS :'description';
REVOKE ALL ON DATABASE :"database" FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE :"database" TO :"app_role";
SQL
  run_sql "${database}" <<'SQL'
CREATE EXTENSION vector;
SQL
}

create_roles
create_database "${HOME_DATABASE}" "Gorbusha ${home_description} (local)"
for (( slot = 1; slot <= GORBUSHA_TEST_DATABASE_COUNT; slot++ )); do
  create_database "${TEST_DATABASE_PREFIX}${slot}" \
    "Prepared test database ${slot} of the ${home_label} (local)"
done

echo "init-home: дом ${GORBUSHA_HOME} готов, тестовых баз: ${GORBUSHA_TEST_DATABASE_COUNT}"
