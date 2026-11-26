"""Uploads from the Sense: verified, decoded, and turned into readings."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from .readings import RoomReading, room_reading
from .signing import verified_payload
from .wire.sense_pb2 import SensorUpload

_TRAILER_LENGTH = 48
# A Sense that has not synced its clock reads around 1970; one that was offline
# flushes hours of backlog. Ahead of the server can only be a broken clock.
_MAX_AHEAD = timedelta(hours=2)
_MAX_BEHIND = timedelta(days=7)

KeyLookup = Callable[[str], bytes | None]


class UnknownDevice(Exception):
    """An upload from a Sense this integration was not set up for."""


@dataclass(frozen=True)
class SensorReport:
    device_id: str
    firmware_version: int
    readings: list[RoomReading]


def sensor_upload(key_for: KeyLookup, body: bytes, now: datetime) -> SensorReport:
    """Verify and decode a per-minute sensor upload."""
    unverified = SensorUpload.FromString(body[:-_TRAILER_LENGTH])
    key = key_for(unverified.device_id)
    if key is None:
        raise UnknownDevice(unverified.device_id)
    upload = SensorUpload.FromString(verified_payload(key, body))
    readings = [room_reading(sample) for sample in upload.samples]
    return SensorReport(
        device_id=upload.device_id,
        firmware_version=upload.firmware_version,
        readings=[r for r in readings if now - _MAX_BEHIND <= r.at <= now + _MAX_AHEAD],
    )
