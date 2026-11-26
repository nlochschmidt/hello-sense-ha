import pytest

from custom_components.hello_sense.protocol.signing import (
    InvalidSignature,
    signed_response,
    verified_payload,
)
from tests.protocol.sense_device import KEY, PAYLOAD, device_accepts, device_signed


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
