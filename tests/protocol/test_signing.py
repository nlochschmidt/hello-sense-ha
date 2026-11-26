import hashlib
import os

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from custom_components.hello_sense.protocol.signing import (
    InvalidSignature,
    signed_response,
    verified_payload,
)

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


def device_accepts(key, body):
    """The Sense's rule for a response: [iv][signature][payload], signature
    decrypts to SHA1(payload) in its first 20 bytes."""
    iv, sig, payload = body[:16], body[16:48], body[48:]
    decryptor = _aes(key, iv).decryptor()
    plain = decryptor.update(sig) + decryptor.finalize()
    return plain[:20] == hashlib.sha1(payload).digest(), payload


def test_accepts_a_request_signed_by_the_device():
    assert verified_payload(KEY, device_signed(PAYLOAD)) == PAYLOAD


def test_ignores_the_signature_padding_the_device_leaves_unset():
    body = device_signed(PAYLOAD, padding=b"\xa5" * 12)
    assert verified_payload(KEY, body) == PAYLOAD


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(device_signed(PAYLOAD, key=bytes(16)), id="signed with another key"),
        pytest.param(b"X" + device_signed(PAYLOAD)[1:], id="payload altered after signing"),
        pytest.param(device_signed(PAYLOAD)[-47:], id="too short to carry a signature"),
    ],
)
def test_rejects_requests_the_device_did_not_sign_with_this_key(body):
    with pytest.raises(InvalidSignature):
        verified_payload(KEY, body)


def test_signs_responses_the_device_accepts():
    accepted, payload = device_accepts(KEY, signed_response(KEY, PAYLOAD))
    assert accepted
    assert payload == PAYLOAD
