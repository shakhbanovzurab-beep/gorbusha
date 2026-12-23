#!/bin/sh
# Старт узла Valkey (ADR 0126). Настройки берутся из valkey.conf при каждом старте; роль — нет:
# после переключения основной и реплика меняются местами, и узел обязан вернуться в той роли,
# которую ему дали часовые. Роль узнаётся по порядку: у часовых; из прежнего файла узла (часовые
# переписывают в нём строку replicaof); при самом первом старте — из INITIAL_PRIMARY.
set -eu
: "${NODE_ADDRESS:?адрес узла не задан}" "${INITIAL_PRIMARY:?первый основной не задан}"
: "${SENTINELS:?адреса часовых не заданы}" "${VALKEY_REPLICATION_PASSWORD:?пароль реплики не задан}"
node=/data/node.conf
journal=/data/appendonlydir
umask 077

# Основной, которого называет хотя бы один часовой; пусто — часовые не ответили или ещё не стоят.
# Вопрос всем сразу: отсутствующий часовой не задерживает старт дольше двух секунд.
named_primary() {
  for sentinel in $SENTINELS; do
    timeout 2 valkey-cli -h "$sentinel" -p 26379 --user locator --no-auth-warning --pass '' \
      sentinel get-primary-addr-by-name gorbusha 2>/dev/null &
  done | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1
}

# Кончившееся место оставляет в журнале дыру: команду, записанную не до конца, Valkey обрезает, но
# следующую пишет с прежнего места, и между ними лежат нули. Работает узел как прежде, а подняться с
# таким журналом уже не может. Проверяются только файлы изменений: базовый файл утилита не узнаёт.
journal_broken() {
  [ -f "$journal/appendonly.aof.manifest" ] || return 1
  sed -n 's/^file \([^ ]*\) .*type i.*$/\1/p' "$journal/appendonly.aof.manifest" | while read -r name; do
    [ ! -s "$journal/$name" ] || valkey-check-aof "$journal/$name" >/dev/null 2>&1 || echo "$name"
  done | grep -q .
}

unusable=""
if [ ! -d "$journal" ]; then unusable=empty; elif journal_broken; then unusable=broken; fi

primary="$(named_primary)"
# Узел без данных, которого часовые помнят основным, потерял диск. Если он поднимется основным, реплика
# скопирует его пустоту. Пока он молчит, часовые за несколько секунд повысят реплику, и он станет её
# копией. То же с испорченным журналом. Сразу после прежней смены часовые начинают новую не раньше чем
# через 20 с, поэтому ждать приходится до 30. Если повышать некого, ждать дольше незачем.
waited=0
while [ -n "$unusable" ] && [ "$primary" = "$NODE_ADDRESS" ] && [ "$waited" -lt 30 ]; do
  sleep 1
  waited=$((waited + 1))
  primary="$(named_primary)"
done
if [ -z "$primary" ]; then
  if [ -f "$node" ]; then
    primary="$(sed -n 's/^\(replicaof\|slaveof\) \([^ ]*\) .*/\2/p' "$node" | tail -n 1)"
    primary="${primary:-$NODE_ADDRESS}"
  else
    primary="$INITIAL_PRIMARY"
  fi
fi

# Испорченный журнал удаляется, только когда основной жив и отвечает: реплика всё равно берёт у него
# полную копию. Иначе он остаётся: это единственные данные, и решает человек (docs/runbooks/staging.md).
if [ "$unusable" = broken ]; then
  if [ "$primary" != "$NODE_ADDRESS" ] &&
    [ "$(VALKEYCLI_AUTH="$VALKEY_REPLICATION_PASSWORD" timeout 2 valkey-cli -h "$primary" \
      --user replicator --no-auth-warning ping 2>/dev/null)" = PONG ]; then
    echo "журнал испорчен: узел заново копирует основной $primary"
    rm -rf "$journal"
  else
    echo "журнал испорчен, а другого основного нет: данные остаются как есть" >&2
  fi
fi

{
  cat /etc/gorbusha-valkey/valkey.conf
  printf 'replica-announce-ip %s\n' "$NODE_ADDRESS"
  printf 'primaryauth %s\n' "$VALKEY_REPLICATION_PASSWORD"
  [ "$primary" = "$NODE_ADDRESS" ] || printf 'replicaof %s 6379\n' "$primary"
} >"$node.next"
mv "$node.next" "$node"
unset VALKEY_REPLICATION_PASSWORD
exec valkey-server "$node"
