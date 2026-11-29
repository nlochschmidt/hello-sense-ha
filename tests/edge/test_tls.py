"""The TLS side of the edge: the Sense's ancient handshake must succeed."""

import socket
import struct
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from tlslite import HandshakeSettings, TLSConnection

from custom_components.hello_sense.edge.tls import TlsCredentials, tls_edge_server
from custom_components.hello_sense.protocol.wire.sense_pb2 import ClockPacket
from tests.edge.memory_backend import MemoryBackend
from tests.protocol.sense_device import KEY, device_accepts, device_signed

SENSE = "0123456789ABCDEF"
SENSE_CIPHER = 0xC014  # TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA


def credentials():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "*.hello.is")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        # The Sense's clock starts decades behind until its first clock sync.
        .not_valid_before(datetime(1950, 1, 1, tzinfo=UTC))
        .not_valid_after(datetime.now(UTC) + timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    return TlsCredentials(
        certificate_pem=cert.public_bytes(serialization.Encoding.PEM).decode(),
        private_key_pem=key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
        ).decode(),
    )


@pytest.fixture
def edge():
    server = tls_edge_server(MemoryBackend(keys={SENSE: KEY}), credentials(), host="127.0.0.1", port=0)
    server.start()
    yield server
    server.stop()


def sense_like_connection(port):
    settings = HandshakeSettings()
    settings.cipherNames = ["aes256"]
    settings.macNames = ["sha"]
    settings.keyExchangeNames = ["ecdhe_rsa"]
    settings.maxVersion = (3, 3)
    connection = TLSConnection(socket.create_connection(("127.0.0.1", port), timeout=5))
    connection.handshakeClientCert(settings=settings)
    return connection


def test_completes_a_handshake_with_the_only_cipher_the_sense_offers(edge):
    connection = sense_like_connection(edge.port)
    assert connection.session.cipherSuite == SENSE_CIPHER
    connection.close()


def test_serves_requests_inside_the_tls_session(edge):
    connection = sense_like_connection(edge.port)
    body = device_signed(ClockPacket(origin=9).SerializeToString())
    half = len(body) // 2
    # The Sense sends each piece of a chunked upload in its own TLS record, so
    # one chunk's bytes can arrive in several records.
    for piece in (
        b"POST / HTTP/1.1\r\nHost: time.hello.is\r\nX-Hello-Sense-Id: " + SENSE.encode() + b"\r\nTransfer-Encoding: chunked\r\n\r\n",
        f"{len(body):x}\r\n".encode(),
        body[:half],
        body[half:],
        b"\r\n0\r\n\r\n",
    ):
        connection.write(piece)
    response = connection.read()
    head, payload = response.split(b"\r\n\r\n", 1)
    assert head.startswith(b"HTTP/1.1 200")
    assert ClockPacket.FromString(device_accepts(KEY, payload)[1]).origin == 9
    connection.close()


def sense_client_hello():
    """The Sense's ClientHello as observed: TLS 1.2, cipher 0xC014 only, and a
    single extension, signature_algorithms. No SNI and no supported_groups, so
    the server has to pick the curve without being told."""
    signature_algorithms = bytes.fromhex("0201020202030401" "0403")
    extension = struct.pack(">HH", 0x000D, len(signature_algorithms) + 2) + struct.pack(">H", len(signature_algorithms)) + signature_algorithms
    hello = (
        b"\x03\x03" + bytes(32)  # version, random
        + b"\x00"  # empty session id
        + struct.pack(">HH", 2, SENSE_CIPHER)
        + b"\x01\x00"  # null compression
        + struct.pack(">H", len(extension)) + extension
    )
    handshake = b"\x01" + struct.pack(">I", len(hello))[1:] + hello
    return b"\x16\x03\x03" + struct.pack(">H", len(handshake)) + handshake


def test_answers_the_sense_exact_hello_with_its_cipher(edge):
    with socket.create_connection(("127.0.0.1", edge.port), timeout=5) as sock:
        sock.sendall(sense_client_hello())
        record = sock.recv(5)
        body = sock.recv(struct.unpack(">H", record[3:5])[0])
    assert record[0] == 0x16, "expected a handshake record, not an alert"
    assert body[0] == 0x02, "expected ServerHello"
    session_id_length = body[38]
    chosen = struct.unpack(">H", body[39 + session_id_length : 41 + session_id_length])[0]
    assert chosen == SENSE_CIPHER
