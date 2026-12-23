"""Files of the Valkey failure stand: staging's own access lists with throwaway passwords."""

import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "deploy" / "staging"))

from valkey_files import GENERATED, sentinel_urls, write_valkey  # noqa: E402 — путь задан выше

STAND_NETWORK = "172.30.43."
STAGING_NETWORK = "172.30.42."


def write(path: Path, text: str, owner: tuple[int, int], mode: int) -> None:
    """Write a stand file with the owner and mode staging uses."""
    path.write_text(text, encoding="utf-8")
    os.chown(path, *owner)
    path.chmod(mode)


def main(folder: Path) -> None:
    """Write the access lists, the start passwords and the addresses for the test client."""
    passwords = {key: secrets.token_urlsafe(24) for key in GENERATED}
    owner = (os.getuid(), os.getgid())
    write_valkey(passwords, folder, owner, write)
    urls = sentinel_urls(passwords).replace(STAGING_NETWORK, STAND_NETWORK)
    write(folder / "sentinel-urls", urls, owner, 0o600)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
