from datetime import UTC, datetime

import pytest

from custom_components.hello_sense.protocol.signing import InvalidSignature
from custom_components.hello_sense.protocol.uploads import DeviceEvent, device_events, sound_report
from custom_components.hello_sense.protocol.wire.sense_pb2 import DeviceLog, SenseState, SoundState
from tests.protocol.sense_device import KEY, device_signed

SENSE = "0123456789ABCDEF"
AT = datetime(2026, 11, 26, 7, 0, 5, tzinfo=UTC)


def keys(device_id):
    return KEY if device_id == SENSE else None


def log(text, kind=DeviceLog.KEY_VALUE, key=KEY):
    body = DeviceLog(unix_time=int(AT.timestamp()), device_id=SENSE, text=text, kind=kind).SerializeToString()
    return device_signed(body, key=key)


def test_turns_gestures_and_alarm_moments_into_events():
    events = device_events(keys, SENSE, log("{alarm: ring}{gesture: wave}{alarm: dismissed}{gesture: hold}"))
    assert events == [
        DeviceEvent("alarm", "ringing", AT),
        DeviceEvent("gesture", "wave", AT),
        DeviceEvent("alarm", "dismissed", AT),
        DeviceEvent("gesture", "hold", AT),
    ]


def test_ignores_other_analytics_and_plain_log_text():
    assert device_events(keys, SENSE, log("{ble_mode: 3}{ble_mode: 3}")) == []
    assert device_events(keys, SENSE, log("{gesture: wave} in a debug line", kind=DeviceLog.TEXT)) == []


def test_rejects_events_the_sense_did_not_sign():
    # Unsigned events would let anything on the network fire automations.
    with pytest.raises(InvalidSignature):
        device_events(keys, SENSE, log("{gesture: wave}", key=bytes(16)))


@pytest.mark.parametrize(
    "sound, finished",
    [
        pytest.param(SoundState(playing=False, file_path="/RINGTONE/NEW001.raw"), True, id="ring ran out"),
        # Dismissing with a wave reports silence without naming the file.
        pytest.param(SoundState(playing=False), False, id="dismissed"),
        pytest.param(SoundState(playing=True, file_path="/RINGTONE/NEW001.raw"), False, id="still ringing"),
        pytest.param(SoundState(playing=False, file_path="/SLPTONES/ST006.RAW"), False, id="sleep sound ended"),
    ],
)
def test_recognises_an_alarm_that_rang_until_its_time_was_up(sound, finished):
    body = device_signed(SenseState(sense_id=SENSE, sound=sound).SerializeToString())
    assert sound_report(keys, SENSE, body).alarm_finished is finished
