"""Every silenced check says why (`.claude/CLAUDE.md`, "Fix the code rather than silencing rules").

A suppression — `noqa`, `type: ignore`, `nosec`, `nosemgrep`, `biome-ignore`,
`react-doctor-disable`, `@ts-expect-error` — is a claim that the rule is wrong here. The claim
needs its reason in the same place: after the marker on the line, or in the comment right above.
"""

import re
from collections.abc import Iterator, Sequence
from pathlib import PurePosixPath

ZONES = frozenset({"backend", "frontend", "contracts", "parity", "scripts", "deploy"})
CODES = r"(?::\s*[A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*)?"
PYTHON = re.compile(
    rf"#\s*(?:noqa\b{CODES}|type:\s*ignore(?:\[[\w\-, ]+\])?|nosec\b(?:\s+B\d+)*"
    r"|nosemgrep(?::\s*[\w.\-]+)?|pragma:\s*no cover)"
)
WEB = re.compile(
    r"(?:biome-ignore(?:-all|-start|-end)?\s+[\w/]+:?"
    r"|eslint-disable(?:-next-line|-line)?(?:\s+[\w@/\-]+)*"
    r"|react-doctor-disable(?:-next-line|-line)?(?:\s+[\w\-]+/[\w\-]+)*"
    r"|nosemgrep(?::\s*[\w.\-]+)?|@ts-(?:ignore|expect-error|nocheck)\b)"
)
MARKERS = {".py": PYTHON, **dict.fromkeys((".ts", ".tsx", ".js", ".mjs", ".css"), WEB)}
WORD = re.compile(r"[^\W\d_]{2,}")
COMMENT_START = ("#", "//", "/*", "*", "{/*")
COMMENT_END = ("*/", "*/}")


def unexplained(path: PurePosixPath, lines: Sequence[str]) -> Iterator[int]:
    """The numbers of the lines whose suppression gives no reason."""
    marker = MARKERS.get(path.suffix)
    if marker is None or path.parts[0] not in ZONES:
        return
    for index, line in enumerate(lines):
        found = marker.search(line)
        if found is None or WORD.search(marker.sub("", line[found.start() :])):
            continue
        above = lines[index - 1].strip() if index else ""
        is_comment = above.startswith(COMMENT_START) or above.endswith(COMMENT_END)
        if not (is_comment and WORD.search(marker.sub("", above))):
            yield index + 1
