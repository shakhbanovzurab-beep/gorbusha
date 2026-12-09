"""`.env.example` section 2 documents every setting the backend reads, with working values."""

from pathlib import Path

import pytest

from gorbusha.composition.features import FEATURES, feature_settings_sections
from gorbusha.core.config.loading import load_settings
from gorbusha.core.config.sections import (
    HomeSettings,
    SettingsSection,
    StorageSettings,
    home_prefix,
)
from gorbusha.core.kernel.homes import Home

ENV_EXAMPLE = Path(__file__).resolve().parents[4] / ".env.example"
SECTION_TWO = "# 2. "
SECTION_THREE = "# 3. "
# Переменные раздела 2, которые читает не F1, а слайс (S07 knowledge).
# Variables read outside a pydantic settings section. `GORBUSHA_ACTIVE_HOMES` selects the
# homes a process may open (ADR 0086); the two Qdrant keys belong to a slice.
READ_BY_SLICES = {"QDRANT_URL", "QDRANT_API_KEY", "GORBUSHA_ACTIVE_HOMES"}


def section_two() -> dict[str, str]:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith(SECTION_TWO))
    end = next(index for index, line in enumerate(lines) if line.startswith(SECTION_THREE))
    assignments = (line.partition("=") for line in lines[start:end] if not line.startswith("#"))
    return {name: value for name, separator, value in assignments if separator}


def settings_variables() -> set[str]:
    variables: set[str] = set()
    # Разделы срезов импортирует список FEATURES; ядро — свои модули.
    for section in {*SettingsSection.__subclasses__(), *feature_settings_sections(FEATURES)}:
        # Разделы дома читаются с префиксом HOME_<RU|EU>_: база и бакет (ADR 0044).
        per_home = section in {HomeSettings, StorageSettings}
        prefixes = [home_prefix(home) for home in Home] if per_home else [""]
        variables |= {
            f"{prefix}{field}".upper() for prefix in prefixes for field in section.model_fields
        }
    return variables


def test_every_setting_is_documented_and_nothing_stale_is() -> None:
    assert set(section_two()) - READ_BY_SLICES == settings_variables()


def test_the_documented_values_start_a_development_process() -> None:
    load_settings(section_two(), feature_settings_sections(FEATURES))


def test_single_home_runtime_opens_only_the_eu_database_and_bucket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GORBUSHA_ACTIVE_HOMES", "eu")

    settings = load_settings(section_two(), feature_settings_sections(FEATURES))

    assert set(settings.homes) == {Home.EU}
    assert set(settings.storage) == {Home.EU}
