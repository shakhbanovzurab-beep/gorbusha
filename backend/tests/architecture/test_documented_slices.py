"""The target architecture names exactly the slices that exist, and each slice explains itself.

ARCHITECTURE.md is normative, so a list that drifted from the code misleads whoever designs the
next feature: this one had named eight slices nobody built and missed twelve that work.
"""

import re
from pathlib import Path
from typing import Final

REPOSITORY: Final = Path(__file__).resolve().parents[3]
ARCHITECTURE: Final = REPOSITORY / "docs/design/ARCHITECTURE.md"
FEATURES: Final = REPOSITORY / "backend/src/gorbusha/features"
CHAPTER: Final = re.compile(r"^## 5\. .*?(?=^## 6\. )", re.MULTILINE | re.DOTALL)
SLICE: Final = re.compile(r"^    - `(\w+)` — ", re.MULTILINE)
# Путь внутри среза в обратных кавычках: `application/orders.py`, `module.py`.
OWN_FILE: Final = re.compile(
    r"`((?:(?:domain|application|channels|infrastructure|contracts|emails|knowledge)/[\w/]*"
    r"|module|settings|contracts)\.py)`"
)


def _slices() -> set[str]:
    return {path.parent.name for path in FEATURES.glob("*/module.py")}


def test_the_architecture_lists_exactly_the_slices_that_exist() -> None:
    chapter = CHAPTER.search(ARCHITECTURE.read_text(encoding="utf-8"))

    assert chapter is not None
    named = SLICE.findall(chapter.group())
    assert sorted(named) == sorted(_slices())


def test_every_slice_has_a_readme() -> None:
    missing = {name for name in _slices() if not (FEATURES / name / "README.md").is_file()}

    assert missing == set()


def test_a_readme_names_only_files_the_slice_has() -> None:
    lost = {
        f"{readme.parent.name}: {path}"
        for readme in FEATURES.glob("*/README.md")
        for path in OWN_FILE.findall(readme.read_text(encoding="utf-8"))
        if not (readme.parent / path).exists()
    }

    assert lost == set()
