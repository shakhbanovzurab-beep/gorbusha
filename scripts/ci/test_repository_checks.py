"""The repository checks themselves: what counts as too long and as an unexplained suppression."""

from pathlib import PurePosixPath

import pytest

from check_repository import length_violation
from suppressions import unexplained

PYTHON = PurePosixPath("backend/src/gorbusha/module.py")
REACT = PurePosixPath("frontend/src/features/leo/ui/chart.tsx")


@pytest.mark.parametrize(
    "line",
    [
        "x = 1  @ noqa: S608",
        "x = 1  @ noqa: PLR0913, PLR0917",
        "x = 1  @ noqa: S608  @ nosec B608",
        "x = 1  @ type: ignore[arg-type]",
        "import files  @ nosemgrep",
    ],
)
def test_a_bare_python_suppression_is_reported(line: str) -> None:
    # «@» вместо решётки: иначе проверка нашла бы подавления в самом этом файле.
    assert list(unexplained(PYTHON, ["y = 2", line.replace("@", "#")])) == [2]


@pytest.mark.parametrize(
    "line",
    [
        "x = 1  # noqa: S608  # nosec B608 — имя из allowlist",
        "x = 1  # type: ignore[arg-type]  # дублёр",
        "except Exception:  # noqa: BLE001 — a broken row is a fallback",
        "x = 1  # an ordinary comment",
    ],
)
def test_a_reason_on_the_line_is_enough(line: str) -> None:
    assert list(unexplained(PYTHON, [line])) == []


def test_a_reason_may_stand_in_the_comment_above_but_not_in_another_marker() -> None:
    marker = "// react-doctor-disable-next-line react-doctor/prefer-dynamic-import"
    assert list(unexplained(REACT, ["// Грузится лениво.", marker])) == []
    assert list(unexplained(REACT, ["      storage, and requests. */}", marker])) == []
    assert list(unexplained(REACT, ["import a from 'a';", marker])) == [2]
    assert list(unexplained(REACT, ["// biome-ignore lint/a11y/useMediaCaption: звонок."])) == []


def test_a_file_over_its_zone_limit_is_reported_unless_generated() -> None:
    assert length_violation(PYTHON, ["x"] * 300) is None
    assert length_violation(PYTHON, ["x"] * 301) is not None
    assert length_violation(REACT, ["x"] * 201) is not None
    assert length_violation(REACT, ["// @generated", *["x"] * 400]) is None
    generated = PurePosixPath("frontend/src/api/generated/schema.ts")
    assert length_violation(generated, ["x"] * 400) is None
