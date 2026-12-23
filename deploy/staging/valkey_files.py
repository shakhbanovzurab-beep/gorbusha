"""Valkey of the staging plane (ADR 0126): its passwords, access lists and addresses.

`render-env.py` writes them with the plane's other files. Run by itself it writes only
Valkey's own files and leaves everything else as it is; with `--sentinels` also the backend's
setting, which only a backend that knows the sentinels may get:

    python3 deploy/staging/valkey_files.py /srv/gorbusha [--sentinels]

- `secrets/valkey.acl` — the users of both nodes: the application without administration,
  the replica, the sentinels, the container's health check;
- `secrets/valkey-sentinel.acl` — the users of the sentinels: each other, the application and
  the nodes asking for the primary;
- `secrets/valkey-node.env`, `secrets/valkey-sentinel.env` — the passwords the start scripts
  write into the servers' own configuration;
- `VALKEY_SENTINEL_URLS` in `.env.staging` — where the backend asks for the primary.
"""

import hashlib
import re
import secrets
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

NODES = ("172.30.42.10", "172.30.42.11")
SENTINELS = ("172.30.42.21", "172.30.42.22", "172.30.42.23")
SENTINEL_SETTING = "VALKEY_SENTINEL_URLS"
GENERATED = ("VALKEY_PASSWORD", "VALKEY_REPLICATION_PASSWORD", "VALKEY_SENTINEL_PASSWORD")
VALKEY_USER = (999, 999)
DEPLOY_USER = "deploy"

# Приложение не управляет сервером: ни CONFIG, ни FLUSHALL, ни KEYS, ни смены роли. INFO и
# журнал медленных команд нужны замеру состояния и разбору сбоев.
APPLICATION_RULES = "~* &* +@all -@admin -@dangerous +info +slowlog|get +slowlog|len"
REPLICA_RULES = "-@all +psync +replconf +ping"
# Набор из документации Valkey: слежение, повышение реплики и перезапись её файла настроек. Пауза
# записи нужна согласованной смене (failover.sh): без неё часовой отвечает OK, но смены не будет.
SENTINEL_RULES = (
    "&* -@all +multi +exec +slaveof +replicaof +failover +ping +info +role +publish +subscribe "
    "+config|rewrite +client|setname +client|setinfo "
    "+client|kill +client|pause +client|unpause +script|kill"
)
PEER_RULES = "&* -@all +ping +info +role +publish +subscribe +psubscribe +sentinel +client|setname"
READER_RULES = "-@all +ping +client|setname +client|setinfo +sentinel|master +sentinel|primary"
# Узел при старте спрашивает только адрес основного: он виден и так всякому в сети плоскости.
LOCATOR_RULES = (
    "-@all +sentinel|get-primary-addr-by-name +sentinel|get-master-addr-by-name"
)

type Writer = Callable[[Path, str, tuple[int, int], int], None]


def user(name: str, password: str | None, rules: str) -> str:
    """One line of an access list; the password is kept as its hash."""
    if password is None:
        return f"user {name} on nopass {rules}"
    return f"user {name} on #{hashlib.sha256(password.encode()).hexdigest()} {rules}"


def node_acl(passwords: dict[str, str]) -> str:
    """The users of a node; both nodes have the same, since either may be the primary."""
    return "\n".join((
        "user default off",
        user("gorbusha", passwords["VALKEY_PASSWORD"], APPLICATION_RULES),
        user("replicator", passwords["VALKEY_REPLICATION_PASSWORD"], REPLICA_RULES),
        user("sentinel", passwords["VALKEY_SENTINEL_PASSWORD"], SENTINEL_RULES),
        user("healthcheck", None, "-@all +ping"),
    )) + "\n"  # fmt: skip


def sentinel_acl(passwords: dict[str, str]) -> str:
    """The users of a sentinel."""
    return "\n".join((
        "user default off",
        user("sentinel", passwords["VALKEY_SENTINEL_PASSWORD"], PEER_RULES),
        user("gorbusha", passwords["VALKEY_PASSWORD"], READER_RULES),
        user("locator", None, LOCATOR_RULES),
        user("healthcheck", None, "-@all +ping"),
    )) + "\n"  # fmt: skip


def sentinel_urls(passwords: dict[str, str]) -> str:
    """The addresses the backend asks for the primary, as `VALKEY_SENTINEL_URLS`."""
    password = quote(passwords["VALKEY_PASSWORD"], safe="")
    return ",".join(f"redis://gorbusha:{password}@{address}:26379" for address in SENTINELS)


def write_valkey(
    passwords: dict[str, str], target: Path, owner: tuple[int, int], write: Writer
) -> None:
    """Write the access lists and the passwords of the start scripts."""
    folder = target / "secrets"
    write(folder / "valkey.acl", node_acl(passwords), VALKEY_USER, 0o600)
    write(folder / "valkey-sentinel.acl", sentinel_acl(passwords), VALKEY_USER, 0o600)
    for name, key in (
        ("valkey-node.env", "VALKEY_REPLICATION_PASSWORD"),
        ("valkey-sentinel.env", "VALKEY_SENTINEL_PASSWORD"),
    ):
        write(folder / name, f"{key}='{passwords[key]}'\n", owner, 0o600)


def with_setting(text: str, name: str, value: str) -> str:
    """The environment file with one setting replaced or added; other lines stay as they are."""
    line = f"{name}='{value}'"
    pattern = re.compile(rf"^{name}=.*$", re.MULTILINE)
    if pattern.search(text):
        return pattern.sub(lambda _match: line, text)
    return text.rstrip("\n") + f"\n{line}\n"


def main(target: Path, *, sentinels: bool) -> None:
    """Write Valkey's files alone; passwords made earlier are kept."""
    import importlib.util  # noqa: PLC0415 — нужен только отдельному запуску
    import pwd  # noqa: PLC0415 — нужен только отдельному запуску

    # Имя render-env.py с дефисом обычным import не взять.
    spec = importlib.util.spec_from_file_location(
        "render_env", Path(__file__).with_name("render-env.py")
    )
    render_env = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render_env)

    account = pwd.getpwnam(DEPLOY_USER)
    owner = (account.pw_uid, account.pw_gid)
    kept = target / "secrets" / "generated.env"
    generated = render_env.read_env(kept)
    for key in GENERATED:
        generated.setdefault(key, secrets.token_urlsafe(48))
    render_env.write_private(kept, render_env.render(generated), owner)
    write_valkey(generated, target, owner, render_env.write_private)
    if not sentinels:
        return
    backend = target / ".env.staging"
    text = with_setting(
        backend.read_text(encoding="utf-8"), SENTINEL_SETTING, sentinel_urls(generated)
    )
    render_env.write_private(backend, text, owner)


if __name__ == "__main__":
    folders = [argument for argument in sys.argv[1:] if argument != "--sentinels"]
    if len(folders) != 1:
        sys.exit("usage: valkey_files.py <staging directory> [--sentinels]")
    main(Path(folders[0]), sentinels="--sentinels" in sys.argv)
