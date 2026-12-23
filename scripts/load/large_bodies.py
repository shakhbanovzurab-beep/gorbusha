"""Large anonymous JSON bodies against the load stand: does the API process survive them?

Every body is refused by validation, so the only question is the memory it takes on the way. The
process is the one that listens on the stand's port; its peak is read from /proc.

    scripts/load/stand.sh api                                          # terminal 1
    backend/.venv/bin/python scripts/load/large_bodies.py --people 40 --megabytes 30
"""

import argparse
import asyncio
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

import aiohttp

PORT = os.environ.get("LOAD_HTTP_PORT", "18080")


def api_process() -> int:
    listeners = subprocess.run(["ss", "-ltnp"], capture_output=True, text=True, check=True).stdout
    line = next(line for line in listeners.splitlines() if f":{PORT} " in line)
    found = re.search(r"pid=(\d+)", line)
    if found is None:
        message = f"no process of this user listens on port {PORT}"
        raise SystemExit(message)
    return int(found.group(1))


def memory(process: int) -> str:
    try:
        status = Path(f"/proc/{process}/status").read_text(encoding="utf-8")
    except FileNotFoundError:
        return "THE PROCESS IS GONE"
    kilobytes = dict(re.findall(r"^(VmRSS|VmHWM):\s+(\d+) kB$", status, re.MULTILINE))
    return f"now {int(kilobytes['VmRSS']) // 1024} MB, peak {int(kilobytes['VmHWM']) // 1024} MB"


async def send(client: aiohttp.ClientSession, path: str, body: bytes) -> str:
    try:
        async with client.post(path, data=body) as answer:
            await answer.read()
            return str(answer.status)
    except aiohttp.ClientError as error:
        return type(error).__name__


async def run(people: int, megabytes: int, path: str) -> None:
    process = api_process()
    body = b'{"email":"a@b.test","password":"' + b"x" * (megabytes * 1_000_000) + b'"}'
    print(f"before: {memory(process)}")
    started = time.perf_counter()
    async with aiohttp.ClientSession(
        f"http://127.0.0.1:{PORT}",
        connector=aiohttp.TCPConnector(limit=0),
        headers={"Content-Type": "application/json"},
    ) as client:
        answers = await asyncio.gather(*(send(client, path, body) for _ in range(people)))
    seconds = time.perf_counter() - started
    print(f"answers in {seconds:.1f} s: {dict(Counter(answers))}")
    print(f"after: {memory(process)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--people", type=int, default=40)
    parser.add_argument("--megabytes", type=int, default=30)
    parser.add_argument("--path", default="/v1/auth/login")
    arguments = parser.parse_args()
    asyncio.run(run(arguments.people, arguments.megabytes, arguments.path))


main()
