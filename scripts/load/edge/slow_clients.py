"""Slow uploads and slow downloads against the isolated edge: does it stay alive?

Started by `scripts/load/edge.sh`, which prepares the edge and its upstream. `up` sends bodies of
31 MB without their last part, so every body stays in the edge's buffers; `down` asks for a 1.9 MB
answer and does not read it. Meanwhile an ordinary visitor opens the sign-in page.
"""

import argparse
import asyncio
import contextlib
import socket
import ssl
import subprocess
import time

NAME = "gorbusha-load-edge"
HOST = "edge.test"
PORT = 8443
UPLOAD_BYTES = 31_000_000
CHUNK = b"a" * 65536
HOLD_SECONDS = 30
STARTS_PER_SECOND = 45
PROBES = 5
PROBE_PAUSE = 4


def insecure_tls() -> ssl.SSLContext:
    """The stand's certificate is its own, made for one run."""
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


TLS = insecure_tls()


def docker(*arguments: str) -> str:
    done = subprocess.run(["docker", *arguments], capture_output=True, text=True, check=False)
    return done.stdout.strip()


def edge_state() -> str:
    state = "{{.State.Status}} oom={{.State.OOMKilled}} restarts={{.RestartCount}}"
    memory = docker("stats", "--no-stream", "--format", "{{.MemUsage}}", NAME)
    return f"{docker('inspect', '-f', state, NAME)} memory={memory}"


async def upload(address: str) -> None:
    _, writer = await asyncio.open_connection(address, PORT, ssl=TLS, server_hostname=HOST)
    head = f"POST /v1/support/tickets HTTP/1.1\r\nHost: {HOST}\r\nContent-Length: {UPLOAD_BYTES}\r\n\r\n"
    writer.write(head.encode())
    for _ in range(UPLOAD_BYTES // len(CHUNK) - 1):
        writer.write(CHUNK)
        await writer.drain()
    await asyncio.sleep(HOLD_SECONDS)
    writer.close()


async def download(address: str, order: int) -> None:
    await asyncio.sleep(order / STARTS_PER_SECOND)
    connection = socket.socket()
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    connection.setblocking(False)
    await asyncio.get_running_loop().sock_connect(connection, (address, PORT))
    reader, writer = await asyncio.open_connection(
        sock=connection, ssl=TLS, server_hostname=HOST, limit=2048
    )
    writer.write(f"GET /api/v2/catalog/market/bulk HTTP/1.1\r\nHost: {HOST}\r\n\r\n".encode())
    await writer.drain()
    await reader.readline()
    await asyncio.sleep(HOLD_SECONDS)
    writer.close()


async def visitor(address: str) -> str:
    """An ordinary person opens the sign-in page while the slow clients hold on."""
    started = time.perf_counter()
    try:
        async with asyncio.timeout(3):
            reader, writer = await asyncio.open_connection(
                address, PORT, ssl=TLS, server_hostname=HOST
            )
            page = f"GET /app/login HTTP/1.1\r\nHost: {HOST}\r\nConnection: close\r\n\r\n"
            writer.write(page.encode())
            answer = await reader.read(20)
            writer.close()
    except (OSError, TimeoutError) as error:
        return f"DEAD ({type(error).__name__})"
    return f"{answer[9:12].decode()} in {1000 * (time.perf_counter() - started):.0f} ms"


async def run(address: str, mode: str, clients: int) -> None:
    print(f"before: {edge_state()}, visitor {await visitor(address)}")
    tasks = [
        asyncio.create_task(upload(address) if mode == "up" else download(address, order))
        for order in range(clients)
    ]
    for number in range(1, PROBES + 1):
        await asyncio.sleep(PROBE_PAUSE)
        broken = sum(task.done() and task.exception() is not None for task in tasks)
        state = await asyncio.to_thread(edge_state)
        seen = await visitor(address)
        print(f"{number * PROBE_PAUSE} s: {state}, visitor {seen}, refused clients {broken}")
    for task in tasks:
        task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await asyncio.gather(*tasks, return_exceptions=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address")
    parser.add_argument("mode", choices=("up", "down"))
    parser.add_argument("clients", type=int)
    arguments = parser.parse_args()
    asyncio.run(run(arguments.address, arguments.mode, arguments.clients))


main()
