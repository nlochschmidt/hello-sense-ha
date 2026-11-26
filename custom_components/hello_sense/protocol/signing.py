"""How the Sense signs what it sends, and how a reply must be signed to be accepted.

Both directions sign with the device's own AES-128 key: AES-CBC over the SHA1 of
the protobuf payload, zero-padded to two blocks. The layouts are mirror images:

    device -> server   [payload][iv 16][signature 32]
    server -> device   [iv 16][signature 32][payload]
"""

import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_IV_LENGTH = 16
_SIGNATURE_LENGTH = 32
_TRAILER_LENGTH = _IV_LENGTH + _SIGNATURE_LENGTH
_SHA1_LENGTH = 20


class InvalidSignature(Exception):
    """The body was not signed by the device holding this key."""


def verified_payload(key: bytes, body: bytes) -> bytes:
    """Return the protobuf payload of a request, if the device signed it."""
    if len(body) < _TRAILER_LENGTH:
        raise InvalidSignature(f"{len(body)} bytes is too short to carry a signature")
    split = len(body) - _TRAILER_LENGTH
    payload, iv, signature = body[:split], body[split : split + _IV_LENGTH], body[split + _IV_LENGTH :]
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    plain = decryptor.update(signature) + decryptor.finalize()
    # Only the hash is compared, never the whole block: the device does not zero
    # the 12 bytes after it, so re-encrypting and comparing ciphertext would
    # reject every genuine request.
    if not hmac.compare_digest(plain[:_SHA1_LENGTH], hashlib.sha1(payload).digest()):
        raise InvalidSignature("signature does not match the payload")
    return payload


def signed_response(key: bytes, payload: bytes) -> bytes:
    """Sign a reply the way the device expects to verify it."""
    iv = os.urandom(_IV_LENGTH)
    block = hashlib.sha1(payload).digest().ljust(_SIGNATURE_LENGTH, b"\x00")
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return iv + encryptor.update(block) + encryptor.finalize() + payload
