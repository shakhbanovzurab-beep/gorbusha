#!/usr/bin/env python3
"""Render the staging environment files from the owner's `.env` (F4 step 3).

Usage, as root on the staging host:

    python3 deploy/staging/render-env.py /root/gorbusha/.env /srv/gorbusha

The owner's file keeps some draft-era names (`SMTP_USER`, `SMTP_TLS_MODE`, the `*_INFO`
mailbox); this script maps them to the settings of `.env.example`, builds the database
addresses with `sslmode=verify-full`, and generates the secrets that only staging uses
(Valkey, the cache, Qdrant, unsubscribe links, the admin sign-in address, Grafana's admin
password, LiveKit's Redis, the VAPID key pair for push). It writes LiveKit's files and the
backend's call settings (`livekit_files.py`, meetings A15). It also writes the observability stack's files (F5 step
10): Alertmanager's bot, chat and heartbeat address, Grafana's password, the probe targets
and the stack's `.env`. Generated secrets are kept in `secrets/generated.env` and reused on
every later run, so rendering again never rotates them. No value is ever printed. Every
written file is mode 600, owned by `deploy`, except those a container's own user reads.
"""

import base64
import hashlib
import os
import pwd
import secrets
import string
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

from livekit_files import (
    CallNames,
    backend_settings,
    edge_settings,
    keys_of,
    probe_lines,
    write_livekit,
)

DEPLOY_USER = "deploy"
# Статический адрес Valkey в сети плоскости: гейт пускает redis:// только на IP частной сети.
VALKEY_ADDRESS = "172.30.42.10"
EDGE_ADDRESS = "172.30.42.2"
INTERNAL_CA = "/run/gorbusha-tls/internal-ca.crt"
TIMEWEB_CA = "/run/gorbusha-tls/timeweb-ca.crt"
STORAGE_ORIGIN_SCHEME = "https://"
SERVER_NAME = "gorbusha.tech"
CALLS = CallNames(SERVER_NAME)
# Модель OpenRouter по умолчанию для заметок встреч, та же, что в .env.example.
NOTES_MODEL = "google/gemini-3.8-flash"
# Расшифровка записей сразу с говорящими (ADR 0073).
TRANSCRIBE_MODEL = "elevenlabs/scribe-v2"
# Модель ассистента витрины (shop_bot, ADR 0081): ответы по товарам умного поиска.
SHOP_BOT_AI_MODEL = "deepseek/deepseek-v4.1-flash-1017"
# Модели Leo до studio (ADR 0068 AG-D4), те же, что в .env.example; владелец может задать свои в .env.
AGENT_STANDARD_MODEL = "google/gemini-3.8-flash"
AGENT_STANDARD_FALLBACK_MODEL = "anthropic/claude-haiku-5.5"
AGENT_UTILITY_MODEL = "google/gemini-3.8-flash"
GENERATED = (
    "VALKEY_PASSWORD",
    "REDIS_CACHE_PASSWORD",
    "QDRANT_API_KEY",
    "EMAIL_LINK_SECRET",
    "ADMIN_LOGIN_SEGMENT",
    "GRAFANA_ADMIN_PASSWORD",
    "LIVEKIT_REDIS_PASSWORD",
    "NOTIFICATIONS_VAPID_PUBLIC_KEY",
    "NOTIFICATIONS_VAPID_PRIVATE_KEY",
)
# Пользователи процессов стека наблюдаемости в их образах: Alertmanager и Prometheus — nobody.
NOBODY = (65534, 65534)
GRAFANA = (472, 0)
OBSERVABILITY_FILES = "compose.yaml:compose.staging.yaml"
# Переменные, которые переходят из файла владельца как есть.
COPIED = (
    "FERNET_KEY",
    "OPENROUTER_API_KEY",
    "OPENROUTER_MANAGEMENT_KEY",
    "OPENAI_API_KEY",
    "GOOGLE_LIVE_API_KEY",
    "MISTRAL_API_KEY",
    "SMTP_HOST",
    "SMTP_PORT",
    "PUBLIC_BASE_URL",
    "IDENTITY_TOKEN_KEYS",
    "IDENTITY_DIRECTORY_HMAC_KEY",
    "IDENTITY_PASSWORD_HASH_ROUNDS",
    "IDENTITY_TURNSTILE_SITE_KEY",
    "IDENTITY_TURNSTILE_SECRET_KEY",
    "IDENTITY_ADMIN_USERNAME",
    "IDENTITY_ADMIN_PASSWORD_HASH",
    "NOTES_MODEL",
    "NOTES_FALLBACK_MODEL",
    "NOTES_TRANSCRIBE_MODEL",
    "NOTES_TRANSCRIBE_FALLBACK_MODEL",
    "AGENT_STANDARD_MODEL",
    "AGENT_STANDARD_FALLBACK_MODEL",
    "AGENT_UTILITY_MODEL",
    "AGENT_UTILITY_FALLBACK_MODEL",
    "AI_MODEL_CONTEXT_TOKENS",
    "AI_MODEL_PROVIDERS",
    # Оплата регистрационного взноса магазина (billing шаг 8).
    "BILLING_TBANK_TERMINAL_KEY",
    "BILLING_TBANK_PASSWORD",
    "BILLING_TBANK_API_URL",
    "BILLING_TBANK_NOTIFICATION_URL",
    "BILLING_TBANK_SUCCESS_URL",
    "BILLING_TBANK_FAIL_URL",
    # Ящики аккаунтов на домене платформы: API Timeweb Mail (ADR 0095).
    "TIMEWEB_TOKEN",
    "TIMEWEB_MAIL_DOMAIN",
    "BILLING_REGISTRATION_AMOUNT_MINOR",
    "BILLING_REGISTRATION_PLAN_SLUG",
    # Push-уведомления: если владелец задал свои ключи в .env, они важнее сгенерированных.
    "NOTIFICATIONS_PUSH_ENABLED",
    "NOTIFICATIONS_VAPID_PUBLIC_KEY",
    "NOTIFICATIONS_VAPID_PRIVATE_KEY",
    "NOTIFICATIONS_VAPID_SUBJECT",
)
# Части бакета: в источнике — HOME_EU_S3_*, у бэкенда — S3_* (ADR 0094).
S3_PARTS = ("ENDPOINT_URL", "REGION", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY")
# Как SMTP_TLS_MODE черновика называется в SMTP_SECURITY.
SMTP_SECURITY = {"ssl": "tls", "tls": "tls", "starttls": "starttls"}


def read_env(path: Path) -> dict[str, str]:
    """Read KEY=VALUE lines; surrounding single or double quotes are removed."""
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, separator, value = line.partition("=")
        if not separator or not key[:1].isupper() or line.startswith("#"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def render(values: dict[str, str]) -> str:
    """One KEY='value' line per entry; values never contain a single quote."""
    lines = []
    for key, value in values.items():
        if "'" in value or "\n" in value:
            message = f"{key}: значение с одинарной кавычкой или переводом строки"
            raise ValueError(message)
        lines.append(f"{key}='{value}'")
    return "\n".join(lines) + "\n"


def write_private(path: Path, text: str, owner: tuple[int, int], mode: int = 0o600) -> None:
    """Write a file readable only by its owner, replacing any earlier one atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.chown(temporary, *owner)
    temporary.chmod(mode)
    temporary.replace(path)


P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
P256_A = P256_P - 3
P256_G = (
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5,
)


def _point_add(first, second):
    if first is None:
        return second
    if second is None:
        return first
    x1, y1 = first
    x2, y2 = second
    if x1 == x2 and (y1 + y2) % P256_P == 0:
        return None
    if first == second:
        slope = (3 * x1 * x1 + P256_A) * pow(2 * y1, P256_P - 2, P256_P) % P256_P
    else:
        slope = (y2 - y1) * pow(x2 - x1, P256_P - 2, P256_P) % P256_P
    x3 = (slope * slope - x1 - x2) % P256_P
    return x3, (slope * (x1 - x3) - y1) % P256_P


def vapid_public_key(private: str) -> str:
    """The uncompressed P-256 public point for a base64url private scalar."""
    raw = private + "=" * (-len(private) % 4)
    scalar = int.from_bytes(base64.urlsafe_b64decode(raw), "big")
    if not 1 <= scalar < P256_P:
        raise ValueError("NOTIFICATIONS_VAPID_PRIVATE_KEY вне диапазона P-256")
    point = None
    addend = P256_G
    while scalar:
        if scalar & 1:
            point = _point_add(point, addend)
        addend = _point_add(addend, addend)
        scalar >>= 1
    if point is None:
        raise ValueError("NOTIFICATIONS_VAPID_PRIVATE_KEY не задаёт точку P-256")
    x, y = point
    return _b64url(b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big"))


def vapid_keypair() -> tuple[str, str]:
    """A P-256 VAPID pair in the raw base64url form pywebpush and the browser accept."""
    private = _b64url((secrets.randbelow(P256_P - 1) + 1).to_bytes(32, "big"))
    return private, vapid_public_key(private)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generated_secrets(path: Path) -> dict[str, str]:
    """Secrets made once for staging and reused on every later run."""
    known = read_env(path) if path.exists() else {}
    alphabet = string.ascii_lowercase + string.digits
    for key in GENERATED:
        if key in known or key.startswith("NOTIFICATIONS_VAPID_"):
            continue
        if key == "ADMIN_LOGIN_SEGMENT":
            known[key] = "staff-" + "".join(secrets.choice(alphabet) for _ in range(12))
        else:
            known[key] = secrets.token_urlsafe(48)
    private = known.get("NOTIFICATIONS_VAPID_PRIVATE_KEY")
    if private and "NOTIFICATIONS_VAPID_PUBLIC_KEY" not in known:
        known["NOTIFICATIONS_VAPID_PUBLIC_KEY"] = vapid_public_key(private)
    elif not private or "NOTIFICATIONS_VAPID_PUBLIC_KEY" not in known:
        known["NOTIFICATIONS_VAPID_PRIVATE_KEY"], known["NOTIFICATIONS_VAPID_PUBLIC_KEY"] = (
            vapid_keypair()
        )
    return known


def database_url(user: str, password: str, server: tuple[str, str, str], ca: str) -> str:
    """A libpq address that checks the server's certificate and host name.

    `server` is the host, the port and the database name.
    """
    host, port, database = server
    netloc_host = f"[{host}]" if ":" in host else host
    return (
        f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@{netloc_host}:{port}"
        f"/{quote(database, safe='')}?sslmode=verify-full&sslrootcert={ca}"
    )


def database_name(source: dict[str, str]) -> str:
    """The name of the one database on its server (ADR 0094)."""
    return source.get("HOME_EU_DATABASE_NAME", "gorbusha")


def acl(user: str, password: str, rules: str) -> str:
    """A Valkey or Redis ACL file: the default user off, one user with a hashed password."""
    digest = hashlib.sha256(password.encode()).hexdigest()
    return (
        "user default off\n"
        f"user {user} on #{digest} {rules}\n"
        # Проверка здоровья контейнера: только PING, без пароля и без доступа к данным.
        "user healthcheck on nopass -@all +ping\n"
    )


def mail_env(source: dict[str, str]) -> dict[str, str]:
    """The two mailboxes, or mail switched off while the owner has none (2026-12-11)."""
    if not source.get("SMTP_USER"):
        return {"EMAIL_DELIVERY_ENABLED": "false"}
    return {
        "EMAIL_DELIVERY_ENABLED": "true",
        "SMTP_SECURITY": SMTP_SECURITY[source["SMTP_TLS_MODE"].lower()],
        "SMTP_ACCOUNT_USER": source["SMTP_USER"],
        "SMTP_ACCOUNT_PASSWORD": source["SMTP_PASSWORD"],
        "SMTP_NOTIFICATIONS_USER": source["SMTP_USER_INFO"],
        "SMTP_NOTIFICATIONS_PASSWORD": source["SMTP_PASSWORD_INFO"],
    }


def backend_env(source: dict[str, str], generated: dict[str, str]) -> dict[str, str]:
    """What every long-running backend role reads; the migrator's password is not here."""
    env = {
        "ENVIRONMENT": "staging",
        "LOG_LEVEL": "INFO",
        "API_DOCS_ENABLED": "false",
        "TRUSTED_PROXY_ADDRESSES": EDGE_ADDRESS,
        "IDENTITY_COOKIE_SECURE": "true",
        "EMAIL_SENDER_NAME": "Gorbusha",
        "EMAIL_LINK_SECRET": generated["EMAIL_LINK_SECRET"],
        "NOTIFICATIONS_VAPID_PUBLIC_KEY": generated["NOTIFICATIONS_VAPID_PUBLIC_KEY"],
        "NOTIFICATIONS_VAPID_PRIVATE_KEY": generated["NOTIFICATIONS_VAPID_PRIVATE_KEY"],
        "NOTIFICATIONS_VAPID_SUBJECT": "mailto:support@gorbusha.tech",
        "VALKEY_URL": f"redis://gorbusha:{quote(generated['VALKEY_PASSWORD'], safe='')}"
        f"@{VALKEY_ADDRESS}:6379/0",
        "REDIS_CACHE_URL": "redis://gorbusha:"
        f"{quote(generated['REDIS_CACHE_PASSWORD'], safe='')}@redis-cache:6379/0",
        "QDRANT_URL": "http://qdrant:6333",
        "QDRANT_API_KEY": generated["QDRANT_API_KEY"],
        # Трейсы ролей — в коллектор стека наблюдаемости (F5); оповещения о бизнес-событиях — в его
        # Alertmanager (ADR 0052).
        "OTEL_EXPORTER_OTLP_ENDPOINT": "http://collector:4318",
        "ALERTING_ENABLED": "true",
        # Скачивания идут через edge, который ставит nosniff и песочницу (FL-D9, ADR 0055 п. 8).
        "FILES_DOWNLOAD_BASE_URL": f"https://{SERVER_NAME}/dl",
        "FILES_UPLOAD_BASE_URL": f"https://{SERVER_NAME}/ul",
        # Модель заметок встреч до studio (notes шаг 6); владелец может задать свою в .env.
        "NOTES_MODEL": NOTES_MODEL,
        "NOTES_TRANSCRIBE_MODEL": TRANSCRIBE_MODEL,
        "SHOP_BOT_AI_MODEL": SHOP_BOT_AI_MODEL,
        "AGENT_STANDARD_MODEL": AGENT_STANDARD_MODEL,
        "AGENT_STANDARD_FALLBACK_MODEL": AGENT_STANDARD_FALLBACK_MODEL,
        "AGENT_UTILITY_MODEL": AGENT_UTILITY_MODEL,
    }
    env |= mail_env(source)
    env |= {key: source[key] for key in COPIED if source.get(key)}
    env |= {f"S3_{part}": source[f"HOME_EU_S3_{part}"] for part in S3_PARTS}
    env |= backend_settings(CALLS, keys_of(source))
    env["DATABASE_URL"] = database_url(
        source["HOME_EU_APP_USER"], source["HOME_EU_APP_PASSWORD"],
        ("pgbouncer", "6432", database_name(source)), INTERNAL_CA,
    )  # fmt: skip
    return env


def storage_origin(endpoint: str) -> str:
    """The bucket's scheme://host[:port], as the edge's downloads reach it; only over TLS."""
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or not parts.netloc:
        sys.exit(f"хранилище не по HTTPS: {parts.scheme}://{parts.netloc}")
    return f"{parts.scheme}://{parts.netloc}"


def probe_targets(source: dict[str, str], domain: str) -> str:
    """Prometheus file_sd targets: health through the edge, the database and calls."""
    lines = [
        "# Пробы staging (render-env.py): здоровье через edge и TCP к базе по частной сети.",
        f'- targets: ["https://{domain}/v1/health"]',
        "  labels: {module: https_health, probe: edge_health}",
    ]
    host = source["HOME_EU_DATABASE_PRIVATE_ADDRESS"]
    port = source.get("HOME_EU_DATABASE_PORT", "5432")
    address = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
    lines += [
        f'- targets: ["{address}"]',
        "  labels: {module: tcp_connect, probe: database}",
    ]
    lines += probe_lines(CALLS)
    return "\n".join(lines) + "\n"


def write_observability(source: dict[str, str], generated: dict[str, str], target: Path,
                        owner: tuple[int, int]) -> None:  # fmt: skip
    """The stack's secrets, probe targets and `.env`; nothing is written without its source."""
    alertmanager = target / "secrets" / "alertmanager"
    alertmanager.mkdir(parents=True, exist_ok=True)
    for name, key in (
        ("telegram-bot-token", "MONITORING_TELEGRAM_BOT_TOKEN"),
        ("telegram-chat-id", "MONITORING_TELEGRAM_CHAT_ID"),
        ("heartbeat-url", "HEARTBEAT_PING_URL"),
    ):
        if source.get(key):
            # Без перевода строки: Alertmanager читает файл целиком (как alertmanager-secrets.sh).
            write_private(alertmanager / name, source[key], NOBODY)
    alertmanager.chmod(0o700)
    os.chown(alertmanager, *NOBODY)
    grafana = target / "secrets" / "grafana"
    write_private(grafana / "admin-password", generated["GRAFANA_ADMIN_PASSWORD"], GRAFANA)
    grafana.chmod(0o700)
    os.chown(grafana, *GRAFANA)
    write_private(target / "telemetry" / "probe-targets" / "probes.yml",
                  probe_targets(source, "gorbusha.tech"), NOBODY, 0o644)  # fmt: skip
    stack = target / "observability" / ".env"
    images = read_env(stack) if stack.exists() else {}
    write_private(stack, render({
        "COMPOSE_FILE": OBSERVABILITY_FILES,
        "GORBUSHA_OBSERVABILITY_IMAGE": images.get(
            "GORBUSHA_OBSERVABILITY_IMAGE", "gorbusha-observability:staging"
        ),
    }), owner)  # fmt: skip


def main(source_path: Path, target: Path) -> None:
    """Render every staging file under `target`."""
    source = read_env(source_path)
    account = pwd.getpwnam(DEPLOY_USER)
    owner = (account.pw_uid, account.pw_gid)
    generated_path = target / "secrets" / "generated.env"
    generated = generated_secrets(generated_path)
    write_private(generated_path, render(generated), owner)
    write_private(target / ".env.staging", render(backend_env(source, generated)), owner)
    # Миграции идут прямо к серверу базы по его имени из сертификата; extra_hosts в Compose
    # ведёт это имя на адрес в частной сети (ADR 0094).
    server = (
        source["HOME_EU_DATABASE_HOST"], source.get("HOME_EU_DATABASE_PORT", "5432"),
        database_name(source),
    )  # fmt: skip
    migrate = {
        "MIGRATION_DATABASE_URL": database_url(
            source["HOME_EU_MIGRATOR_USER"], source["HOME_EU_MIGRATOR_PASSWORD"], server,
            TIMEWEB_CA,
        )
    }  # fmt: skip
    write_private(target / "secrets" / "migrate.env", render(migrate), owner)
    pool = {
        "PGBOUNCER_APP_USER": source["HOME_EU_APP_USER"],
        "PGBOUNCER_APP_PASSWORD": source["HOME_EU_APP_PASSWORD"],
        "PGBOUNCER_SERVER_HOST": source["HOME_EU_DATABASE_HOST"],
        "PGBOUNCER_SERVER_DATABASE": database_name(source),
    }
    write_private(target / "secrets" / "pgbouncer.env", render(pool), owner)
    write_private(
        target / "secrets" / "qdrant.env",
        render({"QDRANT__SERVICE__API_KEY": generated["QDRANT_API_KEY"]}),
        owner,
    )
    # Файлы ACL читают процессы Valkey (uid 999): пароли в них — хеши.
    for name, key, rules in (
        ("valkey", "VALKEY_PASSWORD", "~* &* +@all"),
        ("redis-cache", "REDIS_CACHE_PASSWORD", "~* &* +@all"),
    ):
        write_private(target / "secrets" / f"{name}.acl", acl("gorbusha", generated[key], rules),
                      (999, 999))  # fmt: skip
    write_private(
        target / "secrets" / "cabinet.env",
        render({
            "VITE_TURNSTILE_SITE_KEY": source["IDENTITY_TURNSTILE_SITE_KEY"],
            "VITE_GTM_CONTAINER_ID": "GTM-MLQW5VGQ",
            "VITE_ADMIN_LOGIN_PATH": "/admin/" + generated["ADMIN_LOGIN_SEGMENT"],
        }),
        owner,
    )  # fmt: skip
    # Не секреты: адреса для edge и Compose. Образы задаёт release (шаг 4) или человек.
    endpoint = source["HOME_EU_S3_ENDPOINT_URL"].rstrip("/")
    origins = [endpoint] if endpoint.startswith(STORAGE_ORIGIN_SCHEME) else []
    downloads = {"GORBUSHA_DOWNLOAD_ORIGIN": storage_origin(endpoint)}
    compose = target / ".env"
    images = read_env(compose) if compose.exists() else {}
    write_private(
        compose,
        render({
            "GORBUSHA_BACKEND_IMAGE": images.get("GORBUSHA_BACKEND_IMAGE", "gorbusha-backend:staging"),
            "GORBUSHA_EDGE_IMAGE": images.get("GORBUSHA_EDGE_IMAGE", "gorbusha-edge:staging"),
            "GORBUSHA_SERVER_NAME": SERVER_NAME,
            "GORBUSHA_CSP_STORAGE_ORIGINS": " ".join(origins),
            # extra_hosts PgBouncer и миграций: имя сервера базы → её адрес в частной сети.
            "DATABASE_HOST": source["HOME_EU_DATABASE_HOST"],
            "DATABASE_PRIVATE_ADDRESS": source["HOME_EU_DATABASE_PRIVATE_ADDRESS"],
            **edge_settings(CALLS),
            **downloads,
        }),
        owner,
    )  # fmt: skip
    write_observability(source, generated, target, owner)
    write_livekit(CALLS, source, generated["LIVEKIT_REDIS_PASSWORD"], target, acl, write_private)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: render-env.py <owner .env> <staging directory>")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
