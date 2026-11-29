"""Which alarm the Sense should ring next.

The Sense only ever holds one alarm: the next one. Home Assistant keeps the
alarms, and every reply to the Sense carries whichever alarm rings soonest.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Alarm:
    enabled: bool
    time: time
    # 0 is Monday. No weekdays means the alarm rings once.
    weekdays: frozenset[int]
    sound: int
    ring_seconds: int


@dataclass(frozen=True)
class Ring:
    at: datetime
    alarm: str
    sound: int
    ring_seconds: int


def next_ring(alarms: Mapping[str, Alarm], now: datetime, zone: ZoneInfo) -> Ring | None:
    """The soonest ring strictly after `now`, or None when no alarm is on.

    Compared against the exact time, not the minute: an alarm ringing at
    07:00:00 must not be served again at 07:00:30, or the Sense rings twice.
    """
    today = now.astimezone(zone).date()
    best: Ring | None = None
    for alarm_id, alarm in alarms.items():
        if not alarm.enabled:
            continue
        for days_ahead in range(8):
            day = today + timedelta(days=days_ahead)
            if alarm.weekdays and day.weekday() not in alarm.weekdays:
                continue
            at = datetime.combine(day, alarm.time, tzinfo=zone).astimezone(UTC)
            if at > now:
                if best is None or at < best.at:
                    best = Ring(at=at, alarm=alarm_id, sound=alarm.sound, ring_seconds=alarm.ring_seconds)
                break
    return best
