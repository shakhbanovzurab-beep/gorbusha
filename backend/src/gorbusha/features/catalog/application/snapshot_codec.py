"""Encoding, compressing and decoding a cached catalogue snapshot."""

import asyncio
import gzip
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from gorbusha.features.catalog.infrastructure.snapshot_metrics import SnapshotView

MAGIC = b"gorbusha-catalog-snapshot-1\n"
GZIP_LEVEL = 5


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One complete response body and the state it describes."""

    view: SnapshotView
    version: str
    generated_at: datetime
    fingerprint: str
    items: int
    gzipped: bytes
    age_seconds: float
    source: str

    def body(self) -> bytes:
        """The JSON body, decompressed for a client that did not accept gzip."""
        return gzip.decompress(self.gzipped)


async def snapshot_of(view: SnapshotView, fingerprint: str, items: int, body: bytes) -> Snapshot:
    """Compress a built body in a worker thread so the event loop keeps serving."""
    now = datetime.now(UTC)
    version = f"{now:%Y%m%dT%H%M%S%f}-{uuid4().hex[:8]}"
    gzipped = await asyncio.to_thread(gzip.compress, body, compresslevel=GZIP_LEVEL, mtime=0)
    return Snapshot(
        view=view,
        version=version,
        generated_at=now,
        fingerprint=fingerprint,
        items=items,
        gzipped=gzipped,
        age_seconds=0.0,
        source="database",
    )


def encode(snapshot: Snapshot) -> bytes:
    meta = {
        "view": snapshot.view,
        "version": snapshot.version,
        "generated_at": snapshot.generated_at.isoformat(),
        "fingerprint": snapshot.fingerprint,
        "items": snapshot.items,
        "gzip_bytes": len(snapshot.gzipped),
        "sha256": hashlib.sha256(snapshot.gzipped).hexdigest(),
    }
    line = json.dumps(meta, separators=(",", ":"), ensure_ascii=False).encode()
    return MAGIC + line + b"\n" + snapshot.gzipped


def decode(value: bytes, view: SnapshotView) -> Snapshot | None:
    if not value.startswith(MAGIC):
        return None
    line, separator, gzipped = value[len(MAGIC) :].partition(b"\n")
    if not separator:
        return None
    try:
        meta = json.loads(line)
        if meta.get("view") != view or not isinstance(meta.get("fingerprint"), str):
            return None
        if meta.get("sha256") != hashlib.sha256(gzipped).hexdigest():
            return None
        return Snapshot(
            view=view,
            version=str(meta["version"]),
            generated_at=datetime.fromisoformat(meta["generated_at"]),
            fingerprint=meta["fingerprint"],
            items=int(meta["items"]),
            gzipped=gzipped,
            age_seconds=0.0,
            source="cache",
        )
    except KeyError, TypeError, ValueError:
        return None
