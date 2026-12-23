#!/bin/sh
# Сервер под Valkey (ADR 0126): то, чего нельзя задать в Compose. Повторный запуск ничего не
# пересоздаёт и данных не трогает.
#
#   sh valkey-host.sh /srv/gorbusha        # от root на сервере staging
#
# 1. Ядро не отказывает fork в памяти: перезапись журнала копирует процесс, а память под копию почти
#    не нужна. Без этого при нехватке памяти перезапись срывается.
# 2. Запас памяти у system.slice: memory.low контейнера действует, только если он есть и у родителя.
# 3. Свой диск у каждого узла: файл-образ, смонтированный юнитом systemd. Когда кончается место на
#    общем диске, узел пишет дальше, а сбой одной файловой системы не задевает второй узел.
set -eu
target="${1:?каталог staging, например /srv/gorbusha}"
units=/etc/systemd/system
here="$(dirname "$0")"
# Данных не больше 192 МБ (maxmemory); журнал растёт вдвое, прежде чем перепишется, и на время
# перезаписи рядом лежит новый: 768 МБ хватает и в худшем случае.
size=768M
owner=999:1000

printf 'vm.overcommit_memory = 1\n' >/etc/sysctl.d/60-gorbusha-valkey.conf
sysctl --quiet --load /etc/sysctl.d/60-gorbusha-valkey.conf

# Сумма mem_reservation служб из compose.yaml: восемь ролей по 160 МБ, серверы Redis-протокола — 230 МБ.
install -d -m 755 "$units/system.slice.d"
printf '[Slice]\nMemoryLow=1600M\n' >"$units/system.slice.d/60-gorbusha-valkey.conf"
systemctl daemon-reload

install -d -m 755 "$target/valkey"
for disk in node-1 node-2; do
  image="$target/valkey/$disk.img"
  mount_point="$target/valkey/$disk"
  if [ ! -e "$image" ]; then
    fallocate -l "$size" "$image"
    chmod 600 "$image"
    # Без nodiscard mkfs освободил бы место, которое только что занял fallocate.
    mkfs.ext4 -q -E nodiscard,lazy_itable_init=0,lazy_journal_init=0 -L "gorbusha-$disk" -m 0 "$image"
  fi
  install -d -m 750 "$mount_point"
  unit="$(systemd-escape --path --suffix=mount "$mount_point")"
  sed -e "s|__IMAGE__|$image|" -e "s|__WHERE__|$mount_point|" \
    "$here/systemd/gorbusha-data.mount.in" >"$units/$unit"
  systemctl daemon-reload
  systemctl enable --now "$unit"
  chown "$owner" "$mount_point"
  chmod 750 "$mount_point"
done
