from datetime import UTC, datetime

from custom_components.hello_sense.protocol.clock import clock_reply
from custom_components.hello_sense.protocol.wire.sense_pb2 import ClockPacket
from tests.protocol.sense_device import KEY, device_accepts, device_signed

NOW = datetime(2026, 11, 26, 6, 30, 15, tzinfo=UTC)
SECONDS_1900_TO_NOW = 4_004_663_415  # NOW as seconds since 1900-01-01


def ask_for_the_time(origin):
    return device_signed(ClockPacket(origin=origin).SerializeToString())


def test_answers_with_the_time_counted_from_1900():
    accepted, payload = device_accepts(KEY, clock_reply(KEY, ask_for_the_time(7), NOW))
    reply = ClockPacket.FromString(payload)

    assert accepted
    # Counting from 1970 instead would leave the device 70 years in the past,
    # and every reading it stamps would be thrown away as out of sync.
    assert (reply.transmit & 0xFFFFFFFFFFFFFFFF) >> 32 == SECONDS_1900_TO_NOW
    assert reply.receive == reply.reference == reply.transmit


def test_echoes_the_device_origin_timestamp():
    reply = ClockPacket.FromString(device_accepts(KEY, clock_reply(KEY, ask_for_the_time(123456789), NOW))[1])
    assert reply.origin == 123456789
