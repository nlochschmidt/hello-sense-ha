from datetime import UTC, datetime, timedelta

import pytest

from custom_components.hello_sense.protocol.signing import InvalidSignature
from custom_components.hello_sense.protocol.uploads import UnknownDevice, sensor_upload
from custom_components.hello_sense.protocol.wire.sense_pb2 import RoomSample, SensorUpload
from tests.protocol.sense_device import KEY, device_signed

DEVICE = "0123456789ABCDEF"
NOW = datetime(2026, 11, 26, 7, 0, 30, tzinfo=UTC)


def keys(device_id):
    return KEY if device_id == DEVICE else None


def sample(at=NOW - timedelta(seconds=25), **fields):
    raw = dict(light=1583, temperature=2297, humidity=3186, dust=669, sound_peak=45369, sound_disturbances=2)
    raw.update(fields)
    return RoomSample(unix_time=int(at.timestamp()), **raw)


def upload(*samples, device_id=DEVICE, key=KEY):
    body = SensorUpload(device_id=device_id, firmware_version=4513, samples=samples).SerializeToString()
    return device_signed(body, key=key)


def test_converts_readings_to_room_units():
    (reading,) = sensor_upload(keys, upload(sample()), NOW).readings
    # The board runs 3.89 degrees warm; humidity is corrected through the dew point.
    assert reading.temperature == pytest.approx(19.08)
    assert reading.humidity == pytest.approx(40.44, abs=0.01)
    assert reading.illuminance == pytest.approx(6.04, abs=0.01)
    assert reading.particulates == pytest.approx(115.7, abs=0.1)
    # The sensor's noise floor of 40 dB is replaced by Hello's artificial 25 dB.
    assert reading.sound == pytest.approx(29.31, abs=0.01)
    assert reading.sound_disturbances == 2


def test_stamps_each_reading_with_its_minute():
    (reading,) = sensor_upload(keys, upload(sample(at=datetime(2026, 11, 26, 6, 59, 47, tzinfo=UTC))), NOW).readings
    assert reading.at == datetime(2026, 11, 26, 6, 59, tzinfo=UTC)


def test_keeps_a_backlog_but_drops_readings_from_an_unsynced_clock():
    kept = sample(at=NOW - timedelta(hours=3), temperature=2000)  # flushed after an outage
    from_1970 = sample(at=datetime(1970, 1, 2, tzinfo=UTC), temperature=2100)
    from_the_future = sample(at=NOW + timedelta(hours=3), temperature=2200)
    readings = sensor_upload(keys, upload(kept, from_1970, from_the_future), NOW).readings
    assert [r.temperature for r in readings] == [pytest.approx(16.11)]


def test_identifies_the_sense():
    result = sensor_upload(keys, upload(sample()), NOW)
    assert (result.device_id, result.firmware_version) == (DEVICE, 4513)


def test_rejects_an_unknown_sense():
    with pytest.raises(UnknownDevice):
        sensor_upload(keys, upload(sample(), device_id="FEDCBA9876543210"), NOW)


def test_rejects_an_upload_not_signed_with_the_sense_key():
    with pytest.raises(InvalidSignature):
        sensor_upload(keys, upload(sample(), key=bytes(16)), NOW)


def test_a_reading_missing_a_sensor_leaves_only_that_value_unknown():
    partial = RoomSample(unix_time=int((NOW - timedelta(seconds=25)).timestamp()), temperature=2297)
    (reading,) = sensor_upload(keys, upload(partial), NOW).readings
    assert reading.temperature == pytest.approx(19.08)
    assert (reading.humidity, reading.illuminance, reading.particulates, reading.sound) == (None, None, None, None)
