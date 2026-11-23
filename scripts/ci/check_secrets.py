"""High-signal secret scan over tracked files (G10, security review).

The repository check already refuses tracked `.env` files. This scan adds the shapes that
must never enter a commit: private-key blocks and well-known token prefixes. It reads only
files git tracks, so build output and virtual environments are excluded. Exit 1 on a hit.
"""

import re
import subprocess
import sys
from pathlib import PurePosixPath

PATTERNS = {
    "private key block": re.compile(
        rb"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----"
    ),
    "GitHub token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
    "Slack token": re.compile(rb"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "AWS access key": re.compile(rb"AKIA[0-9A-Z]{16}"),
    "OpenAI key": re.compile(rb"sk-[A-Za-z0-9]{32,}"),
    "Stripe live key": re.compile(rb"sk_live_[A-Za-z0-9]{16,}"),
}

def tracked() -> list[PurePosixPath]:
    output = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True).stdout
    return [PurePosixPath(raw.decode()) for raw in output.split(b"\0") if raw]


def main() -> int:
    findings: list[str] = []
    for path in tracked():
        if path.suffix in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".woff", ".woff2"}:
            continue
        try:
            body = open(path, "rb").read()
        except OSError:
            continue
        for name, pattern in PATTERNS.items():
            if pattern.search(body):
                findings.append(f"{path}: possible {name}")
    for finding in findings:
        print(f"::error::{finding}")
    if findings:
        print(f"{len(findings)} possible secret(s) found.")
        return 1
    print("No high-signal secrets in tracked files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
