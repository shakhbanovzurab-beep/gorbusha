"""What the collaborators of a call's capture share: its services, bounds and clock."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.meetings.application.recording_rules import RecordingLimits
from gorbusha.features.meetings.domain.video_server import BucketTarget, VideoServer
from gorbusha.features.meetings.infrastructure.meetings_metrics import MeetingsMetrics


@dataclass(frozen=True, slots=True)
class RecordingParts:
    """The services every recording collaborator works with."""

    transactions: Transactions
    server: VideoServer
    ports: PortDirectory
    outbox: EventOutbox
    metrics: MeetingsMetrics
    limits: RecordingLimits
    clock: Callable[[], datetime]

    def target(self, key: str | None) -> BucketTarget:
        """Where an egress writes its file: the platform's bucket as LiveKit reaches it."""
        bucket = self.limits.buckets
        return BucketTarget(
            endpoint=self.limits.endpoint or str(bucket.s3_endpoint_url).rstrip("/"),
            region=bucket.s3_region, bucket=bucket.s3_bucket,
            access_key=bucket.s3_access_key_id,
            secret=bucket.s3_secret_access_key.get_secret_value(),
            key=key or "",
        )  # fmt: skip


@dataclass(frozen=True, slots=True)
class Capture:
    """A running capture: whose it is, its row and its room in the SFU."""

    scope: TenancyScope
    recording_id: UUID
    room_name: str
