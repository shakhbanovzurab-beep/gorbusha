"""A small file cache keyed by a fingerprint, safe for parallel imports."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import structlog

from gorbusha.features.catalog.domain.price_intake.sheets import clean_text

log = structlog.stdlib.get_logger(__name__)
CACHE_VERSION = 1


class JsonFileCache:
    """One JSON document per fingerprint under `root/namespace`."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def read(self, namespace: str, key: str) -> dict[str, Any] | None:
        """A cached payload, or None when the key is absent or damaged."""
        path = self._path(namespace, key)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except OSError, ValueError:
            return None
        if not isinstance(raw, dict) or raw.get("version") != CACHE_VERSION:
            return None
        payload = raw.get("payload")
        return payload if isinstance(payload, dict) else None

    def write(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        """Atomically replace one entry; a read-only disk never fails the parse."""
        path = self._path(namespace, key)
        body = json.dumps(
            {"version": CACHE_VERSION, "payload": payload},
            ensure_ascii=False,
            sort_keys=True,
        )
        temporary_path: Path | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            temporary_path = Path(temporary)
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(body)
            temporary_path.replace(path)
            temporary_path = None
        except OSError as error:
            log.warning(
                "Кэш прайс-парсера не записался",
                namespace=namespace,
                error_type=type(error).__name__,
            )
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _path(self, namespace: str, key: str) -> Path:
        safe_namespace = clean_text(namespace).replace("/", "_")
        safe_key = clean_text(key).replace("/", "_")
        return self._root / safe_namespace / f"{safe_key}.json"
