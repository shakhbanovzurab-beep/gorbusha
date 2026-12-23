# Runbook — load, failure and overload runs

How to repeat the measurements of the platform audit
([report](../qa/platform-audit-2026-12-23.md)) and to measure the next change. Everything runs on
the local containers of [compose.dev.yaml](../../compose.dev.yaml) with addresses on loopback only;
no script can reach production. The limits of memory and CPU are those of the production containers.

**Before a run:** the development machine also serves the site. Look at `free -m` first, keep 1.5 GB
available, and run one scenario at a time.

## The stand

```bash
docker compose -f compose.dev.yaml up -d         # once: PostgreSQL, PgBouncer, Valkey, the cache, S3
scripts/load/stand.sh up                         # database gorbusha_load: migrations and seed.sql
LOAD_MEMORY=512M scripts/load/stand.sh api       # one API process on 127.0.0.1:18080
scripts/load/stand.sh workers default            # another terminal, for runs that need the queues
scripts/load/stand.sh scheduler
scripts/load/stand.sh down                       # drops the database and the stand's Valkey keys
```

The seed is 4 suppliers, 200 stores, 3 000 products for each supplier with 3 vendors, 40 000 orders
and 20 000 sales; `LOAD_STORES`, `LOAD_PRODUCTS`, `LOAD_VENDORS`, `LOAD_ORDERS` and `LOAD_SALES`
change it. For query plans on a large history add half a million sales:
`scripts/load/stand.sh psql < scripts/load/volume.sql`.

To compare two versions, export the older one with `git archive`, point `BACKEND_DIR` at its
`backend/` and run the same commands. An older version needs its own database: run `up` with it.

## Load

From `backend/`; `PID` is the API process (`ss -ltnp | grep 18080`). A step is `people:seconds`.

| Question | Command |
|---|---|
| Baseline | `uv run python ../scripts/load/commerce_load.py --scenario reads --steps 10:20 --pid PID` |
| The limit | `… --scenario reads --steps 10:10,40:10,100:10,200:10 --brief` |
| A spike and the way back | `… --scenario reads --steps 5:10,150:10,5:10 --brief` |
| 200 open cabinets with their streams | `… --scenario cabinet --steps 200:60` |
| A soak | `… --scenario cabinet --steps 200:600` |
| Every store opens the catalogue after an import | `… --scenario bulk --steps 10:10,50:10,200:10` |
| Concurrent trade | `… --scenario trade --steps 20:20`, then `scripts/load/stand.sh check` |

`stand.sh check` runs `invariants.sql`: every line but the last must show 0; the last one, units in
stock and delivered, must be the same before and after a run.

**Reading the result.** One process serves about 45 requests a second of the `reads` mix and is
bound by its core. Past that the queue grows, and requests that waited 2 s for a database connection
get 503 with `Retry-After`. That is the intended behaviour. A failure is a timeout, a 500, a process
that died, or one that stays slow after the load is gone.

## Leo's turns

The model is a double on loopback (`leo_model.py`): a call of a real sales query, then 800 tokens over
8 seconds. No key and no money. Four terminals, the first and the last from `backend/`:

```bash
uv run python ../scripts/load/leo_model.py
LOAD_MODEL_URL=http://127.0.0.1:18090/ LOAD_MEMORY=512M scripts/load/stand.sh api
LOAD_MODEL_URL=http://127.0.0.1:18090/ LOAD_MEMORY=512M LOAD_OPS_PORT=19181 scripts/load/stand.sh workers agent
../scripts/load/stand.sh leo --steps 2.9:60,8:60 --process api=PID --process worker=PID
```

A step is `turns-a-second:seconds`; turns arrive at that rate whether or not the platform keeps up. The
design point is 2.9 turns a second for the whole platform at 10 000 DAU and 29 at 100 000, which is 3.6
for each of 8 workers. `agent_busy` means the worker holds its 48 turns: that is the intended refusal, not
a failure. A failure is `run.failed`, a stream that ends early, or a platform time past 500 ms at p95
within the design point.

`leo_model.py --pieces 30` gives a 300-token answer; `--no-read` answers at once, without the query, which is
the turn to use against an older version: it takes the same number of rounds on both.

## Failures of Valkey

The stand starts staging's own nodes and sentinels in a network of their own and breaks them one by one,
while four writers append through the backend's client.

```bash
scripts/load/valkey/stand.sh up
scripts/load/valkey/stand.sh test                    # every scenario, about five minutes
scripts/load/valkey/stand.sh test primary-killed     # one of them
scripts/load/valkey/stand.sh down
```

A line gives the longest time without a write, the refusals, the acknowledged writes that are gone and
whether a lock survived. Expected: a planned switch or a restart about 1 s, a dead or frozen primary about 6 s, nothing lost; a primary that wakes up as it is replaced may lose up to a second. A scenario
fails when more than one second of writes or the lock is gone.

The same failure with the real roles: `api`, `scheduler` and two workers find the primary through the
stand's sentinels, five people place and move orders, and the primary dies in the middle of it.

```bash
scripts/load/stand.sh up                             # the load database, if it is not there yet
scripts/load/valkey/roles.sh                         # about two minutes, needs 1.2 GB of free memory
```

Expected: people see no error, and every event of the run reaches each of its consumers (exit code 0).

## Failures of the services

`failures.py` stands between the API and its services as a TCP proxy, so nothing shared stops. For
each service it refuses connections, lets them hang and slows them down, with people working before,
during and after.

```bash
uv run python ../scripts/load/failures.py --people 10 --seconds 10             # terminal 1, backend/
LOAD_PGBOUNCER_PORT=26433 LOAD_VALKEY_PORT=26379 LOAD_REDIS_CACHE_PORT=26380 \
    LOAD_MEMORY=512M scripts/load/stand.sh api                                 # terminal 2
```

PostgreSQL behind PgBouncer is a separate run: start `scripts/load/stand.sh pooler`, the API with
`LOAD_PGBOUNCER_PORT=26432`, and the script with `--services postgres`.

Expected: without Valkey or the cache people notice nothing; without the database they get 503, never
an endless wait, and the API is well within seconds after the service returns.

## Hostile clients

```bash
backend/.venv/bin/python scripts/load/large_bodies.py --people 40 --megabytes 30   # against the stand
scripts/load/edge.sh gorbusha-edge:<sha> up 40        # unfinished uploads of 31 MB
scripts/load/edge.sh gorbusha-edge:<sha> down 300     # clients that do not read a 1.9 MB answer
```

`edge.sh` starts the release's edge image with the configuration of the working tree and the
production limits in a network of its own, and removes everything it created. With
`LOAD_EDGE_CONFIG=image` it tests the image as it is. Expected: `oom=false`, no restarts, and the
visitor sees 200 within milliseconds all the time.

## After the run

`scripts/load/stand.sh down`, stop the roles with Ctrl+C, and check that `docker ps -a` shows no
`gorbusha-load-*` container.
