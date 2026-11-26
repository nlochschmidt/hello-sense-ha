import pytest

from custom_components.hello_sense.protocol.catalog import SLEEP_SOUNDS
from custom_components.hello_sense.protocol.commands import play_sleep_sound, stop_sleep_sound
from custom_components.hello_sense.protocol.wire.sense_pb2 import CommandBatch


def only_command(payload):
    (command,) = CommandBatch.FromString(payload).commands
    return command


def test_plays_a_sleep_sound_from_the_sd_card_with_gentle_fades():
    play = only_command(play_sleep_sound("Rainfall", volume=100, minutes=30, command_id=7)).play
    assert play.file_path == "/SLPTONES/ST006.RAW"
    assert play.duration_seconds == 1800
    assert (play.fade_in_seconds, play.fade_out_seconds, play.timeout_fade_out_seconds) == (1, 1, 20)


def test_until_stopped_sends_a_long_duration_because_none_plays_the_file_once():
    play = only_command(play_sleep_sound("Rainfall", volume=100, minutes=0, command_id=7)).play
    assert play.duration_seconds >= 24 * 3600


@pytest.mark.parametrize(
    "volume, sense_volume",
    [
        pytest.param(100, 100, id="full"),
        pytest.param(50, 83, id="half as loud is about 10 dB down"),
        pytest.param(25, 67, id="a quarter as loud"),
        # Below 2 the firmware's fade-in underflows into near full volume.
        pytest.param(1, 2, id="never below the firmware's safe minimum"),
    ],
)
def test_scales_volume_to_perceived_loudness(volume, sense_volume):
    assert only_command(play_sleep_sound("Rainfall", volume=volume, minutes=0, command_id=7)).play.volume_percent == sense_volume


def test_stops_with_a_short_fade():
    command = only_command(stop_sleep_sound(command_id=8))
    assert command.HasField("stop") and command.stop.fade_out_seconds == 1


def test_numbers_commands_so_the_sense_can_acknowledge_them():
    command = only_command(stop_sleep_sound(command_id=8))
    assert (command.command_id, command.order) == (8, 8)


def test_knows_every_sleep_sound_the_hello_app_offered():
    assert len(SLEEP_SOUNDS) == 11 and "White Noise" in SLEEP_SOUNDS
