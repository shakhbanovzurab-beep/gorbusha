"""The suppliers' own trees of groups, as their files and 1C name them (ADR 0128)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.catalog.infrastructure.columns import moment, org_id


class CatalogSupplierGroup(ModelBase):
    """One group of a supplier with its path; the source's id keeps it across renames."""

    __tablename__ = "catalog_supplier_groups"
    __table_args__ = (
        CheckConstraint("source IN ('file', '1c')", name="source_known"),
        CheckConstraint("length(external_id) BETWEEN 1 AND 200", name="external_id_length"),
        CheckConstraint("cardinality(path) BETWEEN 1 AND 12", name="path_depth"),
        UniqueConstraint(
            "org_id", "source", "external_id", name="uq_catalog_supplier_groups_external"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = org_id()
    source: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)
    # Названия от верхней группы до самой группы.
    path: Mapped[list[str]] = mapped_column(ARRAY(Text))
    updated_at: Mapped[datetime] = moment(default_now=True)
