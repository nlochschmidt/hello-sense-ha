"""TLS for the edge, with tlslite-ng: the only stack that completes the Sense's handshake.

The Sense offers one cipher suite (TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA) and no
supported_groups extension. OpenSSL 3, LibreSSL and Go refuse to pick an ECDHE
curve without that extension; tlslite-ng defaults to P-256, as Hello's old
OpenSSL 1.0 servers did.
"""

import logging
from dataclasses import dataclass

from tlslite import HandshakeSettings, TLSConnection, X509, X509CertChain, parsePEMKey

from .backend import SenseBackend
from .server import EdgeServer, _Server

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class TlsCredentials:
    """The server certificate the Sense will check against the CA installed on it."""

    certificate_pem: str
    private_key_pem: str


def credentials_problem(credentials: TlsCredentials) -> str | None:
    """Which part of the credentials cannot be used, or None."""
    try:
        X509().parse(credentials.certificate_pem)
    except Exception:
        return "certificate"
    try:
        parsePEMKey(credentials.private_key_pem, private=True)
    except Exception:
        return "private_key"
    return None


def tls_edge_server(backend: SenseBackend, credentials: TlsCredentials, host: str, port: int, poll_seconds: float = 10.0) -> EdgeServer:
    certificate = X509()
    certificate.parse(credentials.certificate_pem)

    class _TlsServer(_Server):
        chain = X509CertChain([certificate])
        key = parsePEMKey(credentials.private_key_pem, private=True)

        def finish_request(self, sock, client_address):
            connection = _SenseTlsConnection(sock)
            try:
                connection.handshakeServer(certChain=self.chain, privateKey=self.key, settings=_SETTINGS)
            except Exception as err:
                _LOGGER.debug("TLS handshake from %s failed: %s", client_address[0], err)
                return
            # The Sense drops connections with a reset rather than a close.
            connection.ignoreAbruptClose = True
            self.RequestHandlerClass(connection, client_address, self)
            connection.close()

    return EdgeServer(backend, host, port, poll_seconds, server_class=_TlsServer)


class _SenseTlsConnection(TLSConnection):
    def recv_into(self, buffer):
        # tlslite returns None at end of stream, which http.server cannot read;
        # and a reset from the Sense is just the end of the stream.
        try:
            data = self.read(len(buffer))
        except OSError:
            return 0
        if not data:
            return 0
        buffer[: len(data)] = data
        return len(data)


def _settings() -> HandshakeSettings:
    settings = HandshakeSettings()
    settings.minVersion = (3, 1)
    settings.maxVersion = (3, 3)
    settings.cipherNames = ["aes256", "aes128"]
    settings.macNames = ["sha", "sha256"]
    settings.keyExchangeNames = ["ecdhe_rsa"]
    settings.eccCurves = ["secp256r1", "x25519"]
    settings.keyShares = []
    return settings


_SETTINGS = _settings()
