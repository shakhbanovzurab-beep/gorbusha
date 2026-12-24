"""The key pass over the sealed columns of core and of every listed slice (ADR 0127)."""

from collections.abc import Sequence

from prometheus_client import CollectorRegistry

from gorbusha.composition.metadata import application_metadata
from gorbusha.core.config.loading import Settings
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.crypto.reencryption import SecretMetrics, SecretReencryption
from gorbusha.core.crypto.sealed_columns import sealed_tables
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.features import FeatureModule


def key_pass(
    settings: Settings,
    transactions: Transactions,
    registry: CollectorRegistry,
    features: Sequence[FeatureModule],
) -> SecretReencryption:
    """The pass under the process's key ring; without a key it opens nothing."""
    crypto = settings.crypto
    ring = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    tables = sealed_tables(application_metadata(features).sorted_tables)
    return SecretReencryption(transactions, ring, tables, SecretMetrics(registry))
