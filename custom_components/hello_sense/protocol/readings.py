"""Room readings in room units, converted the way Hello converted them.

Calibrations are for the original Sense (not the 1.5): it measures its own warm
board along with the room.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from .wire.sense_pb2 import RoomSample

_BOARD_WARMTH = 3.89  # degrees Celsius
_SOUND_UNITS_PER_DB = 1024.0
# The sensor's own noise floor is swapped for an artificial one, so a silent
# room reads about 25 dB rather than 0.
_SENSOR_NOISE_FLOOR_DB = 40.0
_REPORTED_NOISE_FLOOR_DB = 25.0


@dataclass(frozen=True)
class RoomReading:
    at: datetime
    # None where the Sense did not report the sensor that minute.
    temperature: float | None  # degrees Celsius
    humidity: float | None  # percent
    illuminance: float | None  # lux
    particulates: float | None  # micrograms per cubic metre, uncalibrated
    sound: float | None  # decibels, the minute's peak
    sound_disturbances: int


def room_reading(sample: RoomSample) -> RoomReading:
    def reported(field: str) -> bool:
        return sample.HasField(field)

    board_temperature = sample.temperature / 100 if reported("temperature") else None
    sound = sample.sound_peak or sample.sound_peak_disturbance
    return RoomReading(
        at=datetime.fromtimestamp(sample.unix_time, UTC).replace(second=0),
        temperature=None if board_temperature is None else board_temperature - _BOARD_WARMTH,
        humidity=(
            _humidity_in_room(board_temperature, sample.humidity / 100)
            if board_temperature is not None and sample.humidity > 0
            else None
        ),
        illuminance=_lux(sample.light) if reported("light") else None,
        particulates=_particulates(sample.dust) if reported("dust") else None,
        sound=_sound(sound) if sound else None,
        sound_disturbances=sample.sound_disturbances,
    )


def _humidity_in_room(board_temperature: float, board_humidity: float) -> float:
    """Relative humidity at room temperature.

    The sensor measured it at the board's temperature, so it is converted to a
    dew point (which does not depend on temperature) and back. Subtracting
    anything from the humidity itself gives a plausible, wrong number.
    """
    dew_point = _dew_point(board_temperature, board_humidity)
    room = board_temperature - _BOARD_WARMTH
    return _saturation_vapour_pressure(dew_point) / _saturation_vapour_pressure(room) * 100


def _saturation_vapour_pressure(temperature: float) -> float:
    return 6.11 * 10 ** (7.5 * temperature / (237.7 + temperature))


def _dew_point(temperature: float, humidity: float) -> float:
    log_vapour = math.log(humidity * _saturation_vapour_pressure(temperature) / 100)
    return (-430.22 + 237.7 * log_vapour) / (19.08 - log_vapour)


def _lux(raw: int) -> float:
    # Full scale is 8000 lux inside the enclosure; a white Sense lets through half.
    return 2 * min(raw / 4_194_304, 1.0) * 8000


def _particulates(raw: int) -> float:
    density = (raw / 4095) * 4.1076 * (0.5 / 2.9)
    return max(density, 0.001) * 1000


def _sound(raw: int) -> float:
    return max(raw / _SOUND_UNITS_PER_DB - _SENSOR_NOISE_FLOOR_DB + _REPORTED_NOISE_FLOOR_DB, 0.0)
