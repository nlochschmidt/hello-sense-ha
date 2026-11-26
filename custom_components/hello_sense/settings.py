"""What the user configures for a Sense, kept across restarts."""

from dataclasses import asdict, dataclass, field
from datetime import time

from .protocol.alarm import AlarmSlot
from .protocol.wire.sense_pb2 import RingColour

ALARM_SLOTS = 2
COLOURS = {"green": RingColour.GREEN, "yellow": RingColour.YELLOW, "red": RingColour.RED, "blue": RingColour.BLUE}


@dataclass
class SlotSettings:
    enabled: bool = False
    time: str = "07:00:00"
    # 0 is Monday; none means the slot rings once and then switches itself off.
    weekdays: list[int] = field(default_factory=list)
    sound: int = 5  # Dusk
    ring_minutes: int = 2

    def as_alarm_slot(self) -> AlarmSlot:
        return AlarmSlot(
            enabled=self.enabled,
            time=time.fromisoformat(self.time),
            weekdays=frozenset(self.weekdays),
            sound=self.sound,
            ring_seconds=self.ring_minutes * 60,
        )


@dataclass
class Settings:
    slots: list[SlotSettings] = field(default_factory=lambda: [SlotSettings() for _ in range(ALARM_SLOTS)])
    # Ring colours by name, for lights on and lights off.
    colours: list[str] = field(default_factory=lambda: ["green", "green"])
    sleep_sound: str = "Rainfall"
    sleep_volume: int = 50
    sleep_minutes: int = 0
    # Changes with every alarm change, so the Sense never mistakes a new alarm
    # for the one it already holds.
    revision: int = 0

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        return cls(**{**data, "slots": [SlotSettings(**slot) for slot in data["slots"]]})
