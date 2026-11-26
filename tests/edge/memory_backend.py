"""An in-memory stand-in for Home Assistant behind the device edge."""

import queue
from dataclasses import dataclass, field

from custom_components.hello_sense.protocol.alarm import Ring
from custom_components.hello_sense.protocol.wire.sense_pb2 import RingColour


@dataclass
class MemoryBackend:
    keys: dict[str, bytes]
    ring: Ring | None = None
    revision: int = 1
    colours: tuple[int, int] = (RingColour.GREEN, RingColour.GREEN)
    sensor_reports: list = field(default_factory=list)
    pill_reports: list = field(default_factory=list)
    sound_reports: list = field(default_factory=list)
    events: list = field(default_factory=list)
    commands: queue.Queue = field(default_factory=queue.Queue)

    def key_for(self, device_id):
        return self.keys.get(device_id)

    def readings_received(self, report):
        self.sensor_reports.append(report)

    def pills_received(self, report):
        self.pill_reports.append(report)

    def sound_changed(self, device_id, report):
        self.sound_reports.append((device_id, report))

    def events_received(self, device_id, events):
        self.events.append((device_id, events))

    def instructions_for(self, device_id, now):
        return self.ring, self.revision, self.colours

    def next_command(self, device_id, timeout):
        try:
            return self.commands.get(timeout=timeout)
        except queue.Empty:
            return None
