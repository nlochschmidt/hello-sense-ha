"""Which alarm the Sense should ring next.

The Sense only ever holds one alarm: the next one. Home Assistant keeps the
slots, and every reply to the Sense carries whichever slot rings soonest.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class AlarmSlot:
    enabled: bool
    time: time
    # 0 is Monday. No weekdays means the slot rings once.
    weekdays: frozenset[int]
    sound: int
    ring_seconds: int


@dataclass(frozen=True)
class Ring:
    at: datetime
    slot: int
    sound: int
    ring_seconds: int


def next_ring(slots: Sequence[AlarmSlot], now: datetime, zone: ZoneInfo) -> Ring | None:
    """The soonest ring strictly after `now`, or None when no slot is on.

    Compared against the exact time, not the minute: an alarm ringing at
    07:00:00 must not be served again at 07:00:30, or the Sense rings twice.
    """
    today = now.astimezone(zone).date()
    best: Ring | None = None
    for index, slot in enumerate(slots):
        if not slot.enabled:
            continue
        for days_ahead in range(8):
            day = today + timedelta(days=days_ahead)
            if slot.weekdays and day.weekday() not in slot.weekdays:
                continue
            at = datetime.combine(day, slot.time, tzinfo=zone).astimezone(UTC)
            if at > now:
                if best is None or at < best.at:
                    best = Ring(at=at, slot=index, sound=slot.sound, ring_seconds=slot.ring_seconds)
                break
    return best
