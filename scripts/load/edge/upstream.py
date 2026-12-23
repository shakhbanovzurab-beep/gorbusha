"""Stands for the API behind the isolated edge: reads uploads and refuses them, serves 1.9 MB."""

import http.server
import socketserver
from http import HTTPStatus

BODY = b"x" * 1_900_000
CHUNK = 65536


class Handler(http.server.BaseHTTPRequestHandler):
    """Answers like the API does to a stranger's upload and to a catalogue snapshot."""

    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Length", str(len(BODY)))
        self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(BODY)

    def do_POST(self) -> None:
        left = int(self.headers.get("Content-Length", 0))
        while left > 0:
            left -= len(self.rfile.read(min(CHUNK, left)))
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args: object) -> None:
        """Say nothing: the run prints its own table."""


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    """One thread per connection, enough for a few hundred slow clients."""

    daemon_threads = True
    request_queue_size = 512


Server(("0.0.0.0", 8000), Handler).serve_forever()
