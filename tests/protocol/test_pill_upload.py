from datetime import UTC, datetime, timedelta

import pytest

from custom_components.hello_sense.protocol.signing import InvalidSignature
from custom_components.hello_sense.protocol.uploads import UnknownDevice, pill_upload
from custom_components.hello_sense.protocol.wire.sense_pb2 import PillPacket, PillUpload
from tests.protocol.sense_device import KEY, device_signed

SENSE = "0123456789ABCDEF"
PILL = "AAAA0000BBBB1111"
PARTNER_PILL = "CCCC2222DDDD3333"
NOW = datetime(2026, 11, 26, 3, 10, 30, tzinfo=UTC)
AT = datetime(2026, 11, 26, 3, 9, 41, tzinfo=UTC)


def keys(device_id):
    return KEY if device_id == SENSE else None


def motion(pill=PILL, at=AT):
    # Ciphertext we cannot read: its arrival alone says the pill moved.
    return PillPacket(pill_id=pill, encrypted_motion=b"\x13\x37" * 9, received_at=int(at.timestamp()))


def heartbeat(pill=PILL, battery=87):
    return PillPacket(pill_id=pill, battery_percent=battery, uptime_seconds=3600, received_at=int(AT.timestamp()))


def upload(*packets, sense=SENSE, key=KEY):
    return device_signed(PillUpload(device_id=sense, packets=packets).SerializeToString(), key=key)


def test_a_motion_packet_means_the_pill_moved_that_minute():
    (seen,) = pill_upload(keys, upload(motion()), NOW).sightings
    assert (seen.pill_id, seen.moved, seen.at) == (PILL, True, datetime(2026, 11, 26, 3, 9, tzinfo=UTC))


def test_a_heartbeat_reports_battery_without_movement():
    (seen,) = pill_upload(keys, upload(heartbeat(battery=87)), NOW).sightings
    assert (seen.moved, seen.battery) == (False, 87)


def test_reports_each_pill_separately():
    sightings = pill_upload(keys, upload(motion(), heartbeat(pill=PARTNER_PILL)), NOW).sightings
    assert [(s.pill_id, s.moved) for s in sightings] == [(PILL, True), (PARTNER_PILL, False)]


def test_drops_packets_stamped_by_an_unsynced_clock():
    sightings = pill_upload(keys, upload(motion(at=datetime(1970, 1, 2, tzinfo=UTC)), motion(at=AT - timedelta(hours=5))), NOW).sightings
    assert len(sightings) == 1


def test_identifies_the_relaying_sense():
    assert pill_upload(keys, upload(motion()), NOW).device_id == SENSE


def test_rejects_an_unknown_sense():
    with pytest.raises(UnknownDevice):
        pill_upload(keys, upload(motion(), sense="FEDCBA9876543210"), NOW)


def test_rejects_an_upload_not_signed_with_the_sense_key():
    with pytest.raises(InvalidSignature):
        pill_upload(keys, upload(motion(), key=bytes(16)), NOW)
