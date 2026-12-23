"""Heavy libraries are not loaded by a process that never uses them.

Every role of the backend imports the whole composition, so a library imported at the top of one
slice is paid for in memory by each of the eight production processes.
"""

import subprocess
import sys

DEFERRED = ("google.genai", "fpdf", "fontTools", "openpyxl", "lxml", "docx", "pptx", "pypdf")


def test_importing_the_roles_loads_no_library_of_one_rare_action() -> None:
    code = (
        "import sys, gorbusha.entrypoints.cli; "
        f"print(*[name for name in {DEFERRED!r} if name in sys.modules])"
    )

    found = subprocess.run(  # noqa: S603 — свой интерпретатор и постоянный код
        [sys.executable, "-c", code], check=True, capture_output=True, text=True, timeout=120
    )

    assert found.stdout.split() == []
