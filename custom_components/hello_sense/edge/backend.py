"""What the device edge needs from whatever stands behind it (Home Assistant)."""

from datetime import datetime
from typing import Protocol

from ..protocol.alarm import Ring
from ..protocol.uploads import DeviceEvent, PillReport, SensorReport, SoundReport


class SenseBackend(Protocol):
    """Called from the edge's own threads; implementations must be thread-safe."""

    def key_for(self, device_id: str) -> bytes | None:
        """The AES key of a Sense set up in Home Assistant, or None."""

    def readings_received(self, report: SensorReport) -> None: ...

    def pills_received(self, report: PillReport) -> None: ...

    def sound_changed(self, device_id: str, report: SoundReport) -> None: ...

    def events_received(self, device_id: str, events: list[DeviceEvent]) -> None: ...

    def instructions_for(self, device_id: str, now: datetime) -> tuple[Ring | None, int, tuple[int, int]]:
        """The next ring, the alarm revision and the ring colours (lights on, lights off)."""

    def next_command(self, device_id: str, timeout: float) -> bytes | None:
        """Block up to `timeout` seconds for a command payload for this Sense."""
