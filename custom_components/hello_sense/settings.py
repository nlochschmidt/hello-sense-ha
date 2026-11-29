"""What the user configures for a Sense, kept across restarts."""

from dataclasses import asdict, dataclass, field, replace
from datetime import time

from .protocol.alarm import Alarm
from .protocol.wire.sense_pb2 import RingColour

COLOURS = {"green": RingColour.GREEN, "yellow": RingColour.YELLOW, "red": RingColour.RED, "blue": RingColour.BLUE}

# 0 is Monday. Any other combination of days is "Custom".
REPEATS = {
    "Once": frozenset(),
    "Every day": frozenset(range(7)),
    "Weekdays": frozenset(range(5)),
    "Weekends": frozenset({5, 6}),
}
CUSTOM_REPEAT = "Custom"


def repeat_of(weekdays: list[int]) -> str:
    days = frozenset(weekdays)
    return next((name for name, preset in REPEATS.items() if preset == days), CUSTOM_REPEAT)


@dataclass
class AlarmSettings:
    enabled: bool = False
    time: str = "07:00:00"
    # 0 is Monday; none means the alarm rings once and then switches itself off.
    weekdays: list[int] = field(default_factory=list)
    sound: int = 5  # Dusk
    ring_minutes: int = 2

    def as_alarm(self) -> Alarm:
        return Alarm(
            enabled=self.enabled,
            time=time.fromisoformat(self.time),
            weekdays=frozenset(self.weekdays),
            sound=self.sound,
            ring_seconds=self.ring_minutes * 60,
        )


@dataclass
class Settings:
    # By the id of the alarm's subentry.
    alarms: dict[str, AlarmSettings] = field(default_factory=dict)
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
        # Before alarms were subentries, settings held two fixed alarm "slots";
        # upgrading drops them.
        data = {key: value for key, value in data.items() if key != "slots"}
        alarms = {alarm_id: AlarmSettings(**alarm) for alarm_id, alarm in data.pop("alarms", {}).items()}
        return cls(**data, alarms=alarms)

    def for_alarms(self, alarm_ids: list[str]) -> "Settings":
        """These settings for exactly these alarms; a new alarm gets the defaults."""
        return replace(self, alarms={alarm_id: self.alarms.get(alarm_id, AlarmSettings()) for alarm_id in alarm_ids})
