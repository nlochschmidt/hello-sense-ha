"""The device edge: the HTTP(S) server the Sense talks to in place of Hello's cloud."""

import logging
import socket
import threading
from datetime import UTC, datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

from google.protobuf.message import DecodeError

from ..protocol.clock import clock_reply
from ..protocol.instructions import device_instructions
from ..protocol.signing import InvalidSignature, signed_response
from ..protocol.uploads import UnknownDevice, device_events, file_report, pill_upload, sensor_upload, sound_report
from .backend import SenseBackend

_LOGGER = logging.getLogger(__name__)
_DEVICE_HEADER = "X-Hello-Sense-Id"
_MAX_BODY = 256 * 1024
# A connection the Sense abandons must not hold a thread forever; well above
# the long-poll so a waiting /receive is never cut off.
_IDLE_SECONDS = 300


class _Server(ThreadingMixIn, HTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    backend: SenseBackend
    poll_seconds: float

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._open: set[socket.socket] = set()
        self._open_lock = threading.Lock()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(_IDLE_SECONDS)
        with self._open_lock:
            self._open.add(sock)
        return sock, address

    def shutdown_request(self, request):
        with self._open_lock:
            self._open.discard(request)
        super().shutdown_request(request)

    def close_connections(self) -> None:
        """Hang up on every connection still open, so the Sense reconnects."""
        with self._open_lock:
            connections = list(self._open)
        for sock in connections:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_error(self, request, client_address):
        _LOGGER.debug("Connection from %s dropped", client_address[0], exc_info=True)


class EdgeServer:
    """Serves the Sense on one port until stopped. Runs in its own threads."""

    def __init__(self, backend: SenseBackend, host: str, port: int, poll_seconds: float = 10.0, server_class=_Server):
        self._server = server_class((host, port), _SenseRequest)
        self._server.backend = backend
        self._server.poll_seconds = poll_seconds
        self._thread = threading.Thread(target=self._server.serve_forever, name="hello_sense_edge", daemon=True)

    @property
    def port(self) -> int:
        return self._server.server_address[1]

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        # The Sense holds its connection open across requests; left open, it
        # would keep talking to this stopped edge instead of its replacement.
        self._server.close_connections()
        self._server.server_close()


class _SenseRequest(BaseHTTPRequestHandler):
    # The Sense keeps one socket per host and reuses it; HTTP/1.0 would close it
    # after every reply and make each request fail once before a retry.
    protocol_version = "HTTP/1.1"
    server: _Server

    def do_POST(self):
        body = self._read_body()
        device_id = self.headers.get(_DEVICE_HEADER, "")
        backend = self.server.backend
        now = datetime.now(UTC)
        try:
            if self.path == "/in/sense/batch":
                report = sensor_upload(backend.key_for, body, now)
                backend.readings_received(report)
                ring, revision, colours = backend.instructions_for(report.device_id, now)
                self._reply_signed(report.device_id, device_instructions(ring, revision, colours, now))
            elif self.path == "/in/pill":
                pills = pill_upload(backend.key_for, body, now)
                backend.pills_received(pills)
                self._reply_signed(pills.device_id, b"")
            elif self.path == "/in/sense/state":
                sound = sound_report(backend.key_for, device_id, body)
                backend.sound_changed(device_id, sound)
                self._reply_signed(device_id, sound.reply)
            elif self.path == "/in/sense/files":
                self._reply_signed(device_id, file_report(backend.key_for, device_id, body))
            elif self.path == "/logs":
                backend.events_received(device_id, device_events(backend.key_for, device_id, body))
                self._reply(HTTPStatus.NO_CONTENT)
            elif self.path == "/receive":
                self._long_poll(device_id)
            elif self.path == "/":
                # Hello's clock service answered any POST to "/" whatever the Host.
                key = backend.key_for(device_id)
                if key is None:
                    raise UnknownDevice(device_id)
                self._reply(HTTPStatus.OK, clock_reply(key, body, now))
            else:
                self._reply(HTTPStatus.NOT_FOUND)
        except (UnknownDevice, InvalidSignature) as err:
            _LOGGER.warning("Refused %s from %r: %s", self.path, device_id, err)
            self._reply(HTTPStatus.UNAUTHORIZED)
        except DecodeError as err:
            _LOGGER.warning("Unreadable %s from %r: %s", self.path, device_id, err)
            self._reply(HTTPStatus.BAD_REQUEST)
        except Exception:
            # Answer rather than drop the connection the Sense will reuse.
            _LOGGER.exception("Failed to handle %s from %r", self.path, device_id)
            self._reply(HTTPStatus.INTERNAL_SERVER_ERROR)

    def _read_body(self) -> bytes:
        # The Sense's firmware sends every upload chunked, without a Content-Length.
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            return self._read_chunked()
        return self._read_exactly(min(int(self.headers.get("Content-Length") or 0), _MAX_BODY))

    def _read_chunked(self) -> bytes:
        body = bytearray()
        while size := int(self.rfile.readline().split(b";", 1)[0], 16):
            if len(body) + size > _MAX_BODY:
                raise ValueError(f"body over {_MAX_BODY} bytes")
            body += self._read_exactly(size)
            self.rfile.readline()
        while self.rfile.readline() not in (b"\r\n", b"\n", b""):
            pass  # trailer fields, which the Sense never sends
        return bytes(body)

    def _read_exactly(self, size: int) -> bytes:
        # Over TLS a read returns one record at a time, and the Sense spreads a
        # chunk over several records.
        data = bytearray()
        while len(data) < size:
            if not (part := self.rfile.read(size - len(data))):
                raise ConnectionError("connection closed mid-body")
            data += part
        return bytes(data)

    def _long_poll(self, device_id: str) -> None:
        backend = self.server.backend
        key = backend.key_for(device_id)
        if key is None:
            raise UnknownDevice(device_id)
        command = backend.next_command(device_id, self.server.poll_seconds)
        if command is None:
            self._reply(HTTPStatus.NO_CONTENT)
        else:
            self._reply(HTTPStatus.OK, signed_response(key, command))

    def _reply_signed(self, device_id: str, payload: bytes) -> None:
        self._reply(HTTPStatus.OK, signed_response(self.server.backend.key_for(device_id), payload))

    def _reply(self, status: HTTPStatus, body: bytes = b"") -> None:
        # One write: the Sense reads a reply with a single recv(), so headers and
        # body arriving in separate TLS records fail its signature check.
        head = (
            f"HTTP/1.1 {status.value} {status.phrase}\r\n"
            "Content-Type: application/octet-stream\r\n"
            f"Content-Length: {len(body)}\r\n\r\n"
        ).encode()
        self.wfile.write(head + body)
        self.log_request(status.value, len(body))

    def log_message(self, format, *args):
        _LOGGER.debug("%s %s", self.address_string(), format % args)
