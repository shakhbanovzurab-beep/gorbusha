#!/bin/sh
# Restore rehearsal: dump, restore into a throwaway database, compare it with the source.
# It refuses to run unless the target is a different database from the source and --yes is
# given. It never prints a connection string.
#
# The dump keeps owners and privileges: without them the application's role may read no table
# and the functions with their owner's rights belong to whoever restored them. The roles must
# exist on the target's server (gorbusha_migrator, gorbusha_app, gorbusha_sweeper), and
# TARGET_DATABASE_URL signs in as a role that may create objects for them.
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

umask 077
WORK="$(mktemp -d "${TMPDIR:-/tmp}/gorbusha-restore.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT INT TERM
DUMP="${DUMP_FILE:-$WORK/rehearsal.dump}"

# What a restored database must have besides its rows: the schema's revision, the tables the
# application may read, row-level security, the owners of the functions that run as their owner.
FACTS="
  SELECT 'revision', version_num FROM alembic_version
  UNION ALL SELECT 'tables', count(*)::text FROM pg_class
    WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
  UNION ALL SELECT 'tables the application reads', count(*)::text FROM pg_class
    WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p')
      AND has_table_privilege('gorbusha_app', oid, 'SELECT')
  UNION ALL SELECT 'tables with row-level security', count(*)::text FROM pg_class
    WHERE relnamespace = 'public'::regnamespace AND relrowsecurity
  UNION ALL SELECT 'policies', count(*)::text FROM pg_policies WHERE schemaname = 'public'
  UNION ALL SELECT 'indexes', count(*)::text FROM pg_indexes WHERE schemaname = 'public'
  UNION ALL SELECT 'owners of privileged functions',
      coalesce(string_agg(DISTINCT pg_get_userbyid(proowner), ','), '') FROM pg_proc
    WHERE prosecdef AND pronamespace = 'public'::regnamespace
  ORDER BY 1"
ROWS="
  SELECT 'organizations', count(*) FROM organizations
  UNION ALL SELECT 'memberships', count(*) FROM memberships
  UNION ALL SELECT 'orders', count(*) FROM orders
  UNION ALL SELECT 'order_items', count(*) FROM order_items
  UNION ALL SELECT 'sales', count(*) FROM sales
  UNION ALL SELECT 'analytics_account_daily', count(*) FROM analytics_account_daily
  ORDER BY 1"
facts_of() { psql "$1" --no-psqlrc --set ON_ERROR_STOP=1 --tuples-only --no-align --command "$2"; }

facts_of "$SOURCE_DATABASE_URL" "$FACTS" > "$WORK/source.facts"

echo "dumping source (no connection string is printed)"
started=$(date +%s)
pg_dump --format=custom "$SOURCE_DATABASE_URL" > "$DUMP"
dumped=$(date +%s)

echo "restoring into the target"
pg_restore --exit-on-error --clean --if-exists --dbname="$TARGET_DATABASE_URL" "$DUMP"
restored=$(date +%s)

echo "rows in the target: compare them with the source at the backup point"
facts_of "$TARGET_DATABASE_URL" "$ROWS"

facts_of "$TARGET_DATABASE_URL" "$FACTS" > "$WORK/target.facts"
if ! diff -u "$WORK/source.facts" "$WORK/target.facts"; then
  echo "the restored database differs from the source: the application would not work on it" >&2
  exit 1
fi
cat "$WORK/target.facts"
echo "dump $((dumped - started)) s, restore $((restored - dumped)) s; schema, privileges and policies match"
