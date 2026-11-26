import pytest

from custom_components.hello_sense.protocol.signing import InvalidSignature
from custom_components.hello_sense.protocol.uploads import UnknownDevice, file_report, sound_report
from custom_components.hello_sense.protocol.wire.sense_pb2 import FileManifest, SenseState, SoundState
from tests.protocol.sense_device import KEY, device_signed

SENSE = "0123456789ABCDEF"


def keys(device_id):
    return KEY if device_id == SENSE else None


def state(**sound):
    return device_signed(SenseState(sense_id=SENSE, sound=SoundState(**sound)).SerializeToString())


def test_reports_what_the_sense_is_playing():
    report = sound_report(keys, SENSE, state(playing=True, file_path="/SLPTONES/ST007.RAW", volume_percent=40))
    assert (report.playing, report.file_path, report.volume) == (True, "/SLPTONES/ST007.RAW", 40)


def test_reports_silence():
    assert sound_report(keys, SENSE, state(playing=False)).playing is False


def test_echoes_the_state_back_as_the_reply():
    body = state(playing=True, file_path="/SLPTONES/ST007.RAW")
    reply = SenseState.FromString(sound_report(keys, SENSE, body).reply)
    assert reply.sound.file_path == "/SLPTONES/ST007.RAW"


def test_answers_a_file_report_with_an_empty_manifest():
    body = device_signed(b"\x0a\x00")
    assert FileManifest.FromString(file_report(keys, SENSE, body)) == FileManifest()


@pytest.mark.parametrize(
    "device_id, body, error",
    [
        pytest.param("FEDCBA9876543210", device_signed(b""), UnknownDevice, id="unknown sense"),
        pytest.param(SENSE, device_signed(b"", key=bytes(16)), InvalidSignature, id="wrong key"),
    ],
)
def test_rejects_reports_the_sense_did_not_sign(device_id, body, error):
    with pytest.raises(error):
        file_report(keys, device_id, body)
