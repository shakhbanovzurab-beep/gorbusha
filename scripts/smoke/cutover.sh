#!/bin/sh
# Cutover smoke through the edge (G10). Requires curl and jq; CUTOVER_TOKEN is optional but
# the account routes need it. The script never prints the token.
set -eu

BASE="${CUTOVER_BASE_URL:-https://staging.example}"
TOKEN="${CUTOVER_TOKEN:-}"
ROLE="${CUTOVER_ROLE:-supplier}"
FAIL=0

check() {
  name="$1"
  path="$2"
  expected="$3"
  if [ -n "$TOKEN" ]; then
    code="$(curl -sS -o /tmp/gorbusha-smoke-body -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -H "X-Portal-Role: $ROLE" "$BASE$path")"
  else
    code="$(curl -sS -o /tmp/gorbusha-smoke-body -w '%{http_code}' "$BASE$path")"
  fi
  if [ "$code" = "$expected" ]; then
    echo "ok   $name ($code)"
  else
    echo "FAIL $name (expected $expected, got $code)" >&2
    head -c 300 /tmp/gorbusha-smoke-body >&2 || true
    echo >&2
    FAIL=1
  fi
}

check "health" "/v1/health" "200"
if [ "${CUTOVER_EXPECT_DOCS_CLOSED:-1}" = "1" ]; then
  check "openapi is closed" "/openapi.json" "404"
fi
if [ -n "$TOKEN" ]; then
  check "account" "/v1/account" "200"
  check "orders" "/v1/orders" "200"
  if [ "$ROLE" = "store" ]; then
    check "store market" "/v1/catalog/market?limit=1" "200"
  else
    check "catalog" "/v1/catalog/products?limit=1" "200"
  fi
  check "support" "/v1/support/tickets" "200"
  check "calendar" "/v1/calendar/events?from=2026-01-01T00:00:00Z&to=2027-01-01T00:00:00Z" "200"
fi
exit "$FAIL"
