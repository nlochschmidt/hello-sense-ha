"""ClientHellos to show the splitter: the Sense's, and ones that only look similar."""

import ssl
import struct

SENSE_CIPHER = 0xC014
SENSE_SIGNATURE_ALGORITHMS = bytes.fromhex("02010202020304010403")


def _extension(kind: int, data: bytes) -> bytes:
    return struct.pack(">HH", kind, len(data)) + data


def _signature_algorithms(algorithms: bytes = SENSE_SIGNATURE_ALGORITHMS) -> bytes:
    return _extension(0x000D, struct.pack(">H", len(algorithms)) + algorithms)


def _sni(name: str) -> bytes:
    entry = b"\x00" + struct.pack(">H", len(name)) + name.encode()
    return _extension(0x0000, struct.pack(">H", len(entry)) + entry)


def client_hello(ciphers=(SENSE_CIPHER,), extensions=None, session_id=b"", version=b"\x03\x03") -> bytes:
    extensions = [_signature_algorithms()] if extensions is None else extensions
    body = b"".join(extensions)
    hello = (
        version + bytes(32)
        + bytes([len(session_id)]) + session_id
        + struct.pack(">H", 2 * len(ciphers)) + b"".join(struct.pack(">H", c) for c in ciphers)
        + b"\x01\x00"
        + struct.pack(">H", len(body)) + body
    )
    handshake = b"\x01" + struct.pack(">I", len(hello))[1:] + hello
    return b"\x16\x03\x03" + struct.pack(">H", len(handshake)) + handshake


def sense_hello() -> bytes:
    """As observed from a Sense on firmware build 4513."""
    return client_hello()


def modern_hello() -> bytes:
    """What Python's ssl module (OpenSSL) sends for a modern client with SNI."""
    context = ssl.create_default_context()
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    connection = context.wrap_bio(incoming, outgoing, server_hostname="ha.example.com")
    try:
        connection.do_handshake()
    except ssl.SSLWantReadError:
        pass
    return outgoing.read()


LOOKALIKES = {
    "with a hostname": client_hello(extensions=[_signature_algorithms(), _sni("sense-in.hello.is")]),
    "with a second cipher": client_hello(ciphers=(SENSE_CIPHER, 0x002F)),
    "with a different cipher": client_hello(ciphers=(0x002F,)),
    "with other signature algorithms": client_hello(extensions=[_signature_algorithms(bytes.fromhex("0401"))]),
    "with no extensions": client_hello(extensions=[]),
    "resuming a session": client_hello(session_id=b"\x01" * 32),
    "offering TLS 1.0 only": client_hello(version=b"\x03\x01"),
    "a modern client": modern_hello(),
    "plain HTTP": b"GET / HTTP/1.1\r\nHost: ha.example.com\r\n\r\n",
}
