"""The model base: constraint names, the seeded tables, the application metadata."""

from sqlalchemy import CheckConstraint, Column, Integer, MetaData, Table, Text, UniqueConstraint

from gorbusha.composition.metadata import application_metadata, application_models
from gorbusha.core.db.model_base import NAMING_CONVENTION, is_seeded_by_migration, table_info


def sample_metadata() -> MetaData:
    """Two tables, one of them filled by its migration."""
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    Table("notes", metadata, Column("id", Integer, primary_key=True))
    Table(
        "directory_entries",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("email_hmac", Text),
        UniqueConstraint("email_hmac"),
        CheckConstraint("id > 0", name="positive"),
        info=table_info(seeded_by_migration=True),
    )
    return metadata


def test_a_table_is_seeded_by_its_migration_only_when_it_says_so() -> None:
    tables = sample_metadata().tables

    assert not is_seeded_by_migration(tables["notes"])
    assert is_seeded_by_migration(tables["directory_entries"])


def test_constraint_names_follow_the_convention() -> None:
    table = sample_metadata().tables["directory_entries"]

    names = {constraint.name for constraint in table.constraints}

    assert names == {
        "pk_directory_entries",
        "uq_directory_entries_email_hmac",
        "ck_directory_entries_positive",
    }


def test_the_application_metadata_has_exactly_the_listed_models() -> None:
    metadata = application_metadata()

    assert set(metadata.tables) == {model.__tablename__ for model in application_models()}
    assert metadata.naming_convention == NAMING_CONVENTION
    assert application_metadata() is not metadata


def test_the_partition_policies_are_seeded_by_their_migration() -> None:
    assert is_seeded_by_migration(application_metadata().tables["partition_policies"])
