"""Clock sync: the Sense asks for the time over plain HTTP and trusts the signed answer.

Every reading the Sense uploads is stamped with the clock handed out here, so a
wrong answer silently corrupts everything after it.
"""

from datetime import datetime

from .signing import signed_response
from .wire.sense_pb2 import ClockPacket

_SECONDS_1900_TO_1970 = 2_208_988_800
_TRAILER_LENGTH = 48


def clock_reply(key: bytes, request_body: bytes, now: datetime) -> bytes:
    """Answer a clock request with `now`, signed with the device's key.

    The request is not verified: the device's signature on clock requests is not
    needed to answer them, and refusing the clock leaves the device unable to do
    anything else.
    """
    request = ClockPacket.FromString(request_body[:-_TRAILER_LENGTH])
    fixed_point = (int(now.timestamp()) + _SECONDS_1900_TO_1970) << 32
    # The field is a signed 64-bit integer; NTP time past 2036 sets the top bit.
    timestamp = fixed_point - (1 << 64) if fixed_point >= 1 << 63 else fixed_point
    reply = ClockPacket(
        reference=timestamp,
        receive=timestamp,
        transmit=timestamp,
        origin=request.origin,
    )
    return signed_response(key, reply.SerializeToString())
