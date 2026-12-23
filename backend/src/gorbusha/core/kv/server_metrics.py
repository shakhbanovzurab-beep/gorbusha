"""Gauges of the Valkey servers themselves: memory, durability, replication (§16.5, ADR 0126).

They are properties of a server, not of a process, so one process — the scheduler — sets them
(`ServerMonitor`). `server` is `valkey`, the primary of the tasks and locks, or `cache`. The
replica is seen from the primary: whether one is connected and how far behind it is.
"""

from collections.abc import Mapping

from prometheus_client import CollectorRegistry, Gauge

type Fields = Mapping[str, object]

SERVER_LABEL = ("server",)
OK = "ok"


class ServerGauges:
    """What `INFO` of a server says about its health."""

    def __init__(self, registry: CollectorRegistry) -> None:
        def gauge(name: str, text: str) -> Gauge:
            return Gauge(f"gorbusha_valkey_{name}", text, SERVER_LABEL, registry=registry)

        self._up = gauge("up", "Ответил ли сервер последнему замеру")
        self._memory = gauge("memory_bytes", "Память, занятая данными и буферами")
        self._memory_limit = gauge("memory_limit_bytes", "Предел памяти сервера, maxmemory")
        self._clients = gauge("clients", "Открытые соединения с сервером")
        self._rejected = gauge("rejected_connections", "Отказанные соединения со старта сервера")
        self._evicted = gauge("evicted_keys", "Вытесненные ключи со старта сервера")
        self._started = gauge("start_time_seconds", "Время старта сервера, Unix")
        self._writable = gauge("persistence_ok", "Пишет ли сервер журнал на диск без ошибок")
        self._delayed = gauge("delayed_fsyncs", "Записи на диск, которые ждали прежнюю, со старта")
        self._replicas = gauge("replicas_online", "Реплики, которые получают изменения")
        self._lag = gauge("replica_lag_bytes", "На сколько байт отстаёт самая медленная реплика")
        self.sentinels = gauge("sentinels_answering", "Часовые, которые знают исправный основной")

    def silent(self, server: str) -> None:
        """The server did not answer: only `up` changes, the rest keeps its last value."""
        self._up.labels(server=server).set(0)

    def record(self, server: str, info: Fields, now: float) -> None:
        """Set every gauge from one reply of `INFO`."""
        replicas = [
            replica
            for name, replica in info.items()
            if name.removeprefix("slave").isdigit() and isinstance(replica, Mapping)
        ]
        online = [replica for replica in replicas if replica.get("state") == "online"]
        offset = number(info, "master_repl_offset")
        lags = [max(offset - number(replica, "offset"), 0.0) for replica in online]
        values = {
            self._up: 1.0,
            self._memory: number(info, "used_memory"),
            self._memory_limit: number(info, "maxmemory"),
            self._clients: number(info, "connected_clients"),
            self._rejected: number(info, "rejected_connections"),
            self._evicted: number(info, "evicted_keys"),
            self._started: now - number(info, "uptime_in_seconds"),
            self._writable: float(persistence_ok(info)),
            self._delayed: number(info, "aof_delayed_fsync"),
            self._replicas: float(len(online)),
            self._lag: max(lags, default=0.0),
        }
        for gauge, value in values.items():
            gauge.labels(server=server).set(value)


def persistence_ok(info: Fields) -> bool:
    """Whether the last write, rewrite and snapshot succeeded; a full disk fails the first."""
    names = ("aof_last_write_status", "aof_last_bgrewrite_status", "rdb_last_bgsave_status")
    return all(info.get(name, OK) == OK for name in names)


def number(fields: Fields, name: str) -> float:
    """A numeric field of `INFO`; 0 when the server does not report it."""
    value = fields.get(name, 0)
    return float(value) if isinstance(value, int | float | str) else 0.0
