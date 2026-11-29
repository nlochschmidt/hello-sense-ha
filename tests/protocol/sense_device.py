"""Stand-in for the Sense: signs requests and checks replies the way its firmware does."""

import hashlib
import os

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

KEY = bytes(range(16))
PAYLOAD = b"\x08\x01\x12\x04demo"


def _aes(key, iv):
    return Cipher(algorithms.AES(key), modes.CBC(iv))


def device_signed(payload, key=KEY, padding=b"\x00" * 12):
    """A request body the way the Sense builds one: [payload][iv][signature].

    The signature is AES-CBC over SHA1(payload) followed by 12 bytes the device
    never zeroes, so they can be anything.
    """
    iv = os.urandom(16)
    encryptor = _aes(key, iv).encryptor()
    sig = encryptor.update(hashlib.sha1(payload).digest() + padding) + encryptor.finalize()
    return payload + iv + sig


def in_chunks(body, size=16):
    """The pieces the Sense sends a body in. Its firmware sends every upload with
    Transfer-Encoding: chunked and no Content-Length."""
    return [body[i : i + size] for i in range(0, len(body), size)]


def device_accepts(key, body):
    """The Sense's rule for a response: [iv][signature][payload], signature
    decrypts to SHA1(payload) in its first 20 bytes."""
    iv, sig, payload = body[:16], body[16:48], body[48:]
    decryptor = _aes(key, iv).decryptor()
    plain = decryptor.update(sig) + decryptor.finalize()
    return plain[:20] == hashlib.sha1(payload).digest(), payload
