"""`gorbusha files bucket-rules [--home ru|eu]`: the operator puts ADR 0055's rules on the buckets.

Each home's bucket gets its lifecycle rules (incomplete multipart uploads aborted after a
day, `transient/` expired after 3 days) and the CORS rule for the cabinet's origins: the
public address's (`PUBLIC_BASE_URL`) and any in `CORS_ALLOWED_ORIGINS`, such as a
development server's. The keys need the right to configure the bucket; a repeat
changes nothing. The command answers per home and exits non-zero if any home failed.
"""

from collections.abc import Mapping, Sequence
from typing import Final

import structlog
from botocore.exceptions import BotoCoreError, ClientError

from gorbusha.composition.features import FEATURES
from gorbusha.composition.startup import load_process_settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.homes import Home
from gorbusha.core.observability.logs import configure_logging
from gorbusha.core.observability.metrics import ObservabilityMetrics, build_metrics_registry
from gorbusha.core.storage.s3_client import open_s3_client
from gorbusha.features.files.channels.bucket_rules import apply_bucket_rules, cabinet_origins

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
log = structlog.stdlib.get_logger(__name__)


async def run_bucket_rules(environ: Mapping[str, str], homes: Sequence[Home]) -> int:
    """Apply the rules to each named home's bucket; return the exit code."""
    role = ProcessRole.FILES
    settings = load_process_settings(environ, role, FEATURES)
    if settings is None:
        return EXIT_FAILED
    pipeline = configure_logging(
        settings.observability, role, ObservabilityMetrics(build_metrics_registry())
    )
    origins = cabinet_origins(
        str(settings.email.public_base_url),
        [str(origin) for origin in settings.web.cors_allowed_origins],
    )
    failed = 0
    try:
        for home in homes:
            storage = settings.storage[home]
            try:
                async with open_s3_client(storage) as client:
                    await apply_bucket_rules(client, storage.s3_bucket, origins)
            except (ClientError, BotoCoreError, ValueError) as error:
                failed += 1
                log.error(
                    "Правила бакета не применены", home=home.value, reason=type(error).__name__
                )
                continue
            log.info("Правила бакета применены", home=home.value)
    finally:
        pipeline.close()
    return EXIT_FAILED if failed else EXIT_OK
