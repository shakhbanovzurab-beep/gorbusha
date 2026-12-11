"""The transcript archive of benches without a bucket: none of their meetings is archived."""

from typing import Final

from gorbusha.features.notes.infrastructure.transcript_archive import TranscriptArchive
from tests.support.unused_objects import UNUSED_OBJECTS

NO_ARCHIVE: Final = TranscriptArchive(UNUSED_OBJECTS)
