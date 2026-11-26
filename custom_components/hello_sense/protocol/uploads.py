"""Uploads from the Sense: verified, decoded, and turned into readings."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from google.protobuf.message import Message

from .readings import RoomReading, room_reading
from .signing import verified_payload
from .wire.sense_pb2 import FileManifest, PillUpload, SenseState, SensorUpload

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


@dataclass(frozen=True)
class PillSighting:
    pill_id: str
    at: datetime
    # The pill only sends a motion packet for a minute in which it moved; it
    # stays silent while still. The motion itself is encrypted with the pill's
    # own key and is not needed for this.
    moved: bool
    battery: int | None


@dataclass(frozen=True)
class PillReport:
    device_id: str
    sightings: list[PillSighting]


def sensor_upload(key_for: KeyLookup, body: bytes, now: datetime) -> SensorReport:
    """Verify and decode a per-minute sensor upload."""
    upload = _verified(key_for, body, SensorUpload)
    readings = [room_reading(sample) for sample in upload.samples]
    return SensorReport(
        device_id=upload.device_id,
        firmware_version=upload.firmware_version,
        readings=[r for r in readings if _plausible(r.at, now)],
    )


def pill_upload(key_for: KeyLookup, body: bytes, now: datetime) -> PillReport:
    """Verify and decode the pill packets a Sense relays."""
    upload = _verified(key_for, body, PillUpload)
    sightings = [
        PillSighting(
            pill_id=packet.pill_id,
            at=datetime.fromtimestamp(packet.received_at, UTC).replace(second=0),
            moved=bool(packet.encrypted_motion),
            battery=packet.battery_percent if packet.HasField("battery_percent") else None,
        )
        for packet in upload.packets
    ]
    return PillReport(device_id=upload.device_id, sightings=[s for s in sightings if _plausible(s.at, now)])


@dataclass(frozen=True)
class SoundReport:
    playing: bool
    file_path: str | None
    volume: int | None
    # The payload to sign and send back: the Sense expects its state echoed.
    reply: bytes


def sound_report(key_for: KeyLookup, device_id: str, body: bytes) -> SoundReport:
    """Decode what the Sense says it is playing, sent whenever playback starts or stops."""
    payload = _verified_from(key_for, device_id, body)
    sound = SenseState.FromString(payload).sound
    return SoundReport(
        playing=sound.playing,
        file_path=sound.file_path if sound.HasField("file_path") else None,
        volume=sound.volume_percent if sound.HasField("volume_percent") else None,
        reply=payload,
    )


def file_report(key_for: KeyLookup, device_id: str, body: bytes) -> bytes:
    """Accept the Sense's list of SD card files; the reply asks for no changes."""
    _verified_from(key_for, device_id, body)
    return FileManifest().SerializeToString()


def _verified_from(key_for: KeyLookup, device_id: str, body: bytes) -> bytes:
    """The payload of a report that names its Sense in a header, not in the body."""
    key = key_for(device_id)
    if key is None:
        raise UnknownDevice(device_id)
    return verified_payload(key, body)


def _verified[M: Message](key_for: KeyLookup, body: bytes, message: type[M]) -> M:
    """Decode an upload signed with the key of the Sense it names."""
    claimed = message.FromString(body[:-_TRAILER_LENGTH]).device_id
    return message.FromString(_verified_from(key_for, claimed, body))


def _plausible(at: datetime, now: datetime) -> bool:
    return now - _MAX_BEHIND <= at <= now + _MAX_AHEAD
