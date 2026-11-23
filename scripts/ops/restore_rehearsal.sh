#!/bin/sh
# Restore rehearsal for one home: dump, restore into a throwaway database, compare counts.
# It refuses to run unless the target is a different database from the source and --yes is
# given. It never prints a connection string.
#
#   SOURCE_DATABASE_URL=... TARGET_DATABASE_URL=... scripts/ops/restore_rehearsal.sh --yes
set -eu

[ "${1:-}" = "--yes" ] || { echo "pass --yes after checking SOURCE_DATABASE_URL and TARGET_DATABASE_URL" >&2; exit 2; }
: "${SOURCE_DATABASE_URL:?set SOURCE_DATABASE_URL}"
: "${TARGET_DATABASE_URL:?set TARGET_DATABASE_URL}"
if [ "$SOURCE_DATABASE_URL" = "$TARGET_DATABASE_URL" ]; then
  echo "source and target are the same database; refusing" >&2
  exit 2
fi

DUMP="${DUMP_FILE:-/tmp/gorbusha-restore-rehearsal.dump}"
trap 'rm -f "$DUMP"' EXIT INT TERM

echo "dumping source (no connection string is printed)"
pg_dump --format=custom --no-owner --no-privileges "$SOURCE_DATABASE_URL" > "$DUMP"

echo "restoring into the target"
pg_restore --no-owner --no-privileges --clean --if-exists --dbname="$TARGET_DATABASE_URL" "$DUMP"

echo "row counts in the target"
psql "$TARGET_DATABASE_URL" --no-psqlrc --tuples-only --command "
  SELECT 'organizations', count(*) FROM organizations
  UNION ALL SELECT 'memberships', count(*) FROM memberships
  UNION ALL SELECT 'orders', count(*) FROM orders
  UNION ALL SELECT 'order_items', count(*) FROM order_items
  UNION ALL SELECT 'sales', count(*) FROM sales
  UNION ALL SELECT 'analytics_account_daily', count(*) FROM analytics_account_daily
  ORDER BY 1;
"

echo "schema revision"
psql "$TARGET_DATABASE_URL" --no-psqlrc --tuples-only --command "SELECT version_num FROM alembic_version;"

echo "restore rehearsal finished; compare the counts with the source at the backup point"
