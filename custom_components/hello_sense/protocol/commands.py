"""Commands for the Sense, delivered as the answer to its /receive long-poll."""

import math

from .catalog import SLEEP_SOUNDS
from .wire.sense_pb2 import Command, CommandBatch, PlaySound, StopSound

# A gentle second in and out; a sleep timer running out fades over 20 seconds
# so the ending does not wake anyone.
_FADE_SECONDS = 1
_TIMER_FADE_SECONDS = 20
# "Until stopped": without a duration the firmware plays the file once.
_UNTIL_STOPPED_SECONDS = 7 * 24 * 3600
# Below this the firmware's fade-in arithmetic underflows into near full volume.
_MIN_SENSE_VOLUME = 2
_MAX_DECIBELS = 60.0


def play_sleep_sound(name: str, volume: int, minutes: int, command_id: int) -> bytes:
    """Play a sleep sound; `volume` is perceived loudness in percent, `minutes` 0 means until stopped."""
    play = PlaySound(
        file_path=SLEEP_SOUNDS[name],
        volume_percent=_sense_volume(volume),
        duration_seconds=minutes * 60 if minutes else _UNTIL_STOPPED_SECONDS,
        fade_in_seconds=_FADE_SECONDS,
        fade_out_seconds=_FADE_SECONDS,
        timeout_fade_out_seconds=_TIMER_FADE_SECONDS,
    )
    return _batch(Command(type=Command.PLAY_SOUND, play=play), command_id)


def stop_sleep_sound(command_id: int) -> bytes:
    return _batch(Command(type=Command.STOP_SOUND, stop=StopSound(fade_out_seconds=_FADE_SECONDS)), command_id)


def _batch(command: Command, command_id: int) -> bytes:
    command.command_id = command_id
    command.order = command_id
    return CommandBatch(commands=[command]).SerializeToString()


def _sense_volume(perceived: int) -> int:
    """The firmware scales linearly up to 60 dB; halving perceived loudness is about 10 dB."""
    decibels = _MAX_DECIBELS + 33.22 * math.log10(max(perceived, 1) / 100)
    return max(round(decibels / _MAX_DECIBELS * 100), _MIN_SENSE_VOLUME)
