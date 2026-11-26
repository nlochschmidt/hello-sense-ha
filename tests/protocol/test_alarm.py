from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import pytest

from custom_components.hello_sense.protocol.alarm import AlarmSlot, next_ring

ZONE = ZoneInfo("Europe/London")
WEEKDAYS = frozenset(range(5))
WEEKEND = frozenset({5, 6})


def local(*args):
    return datetime(*args, tzinfo=ZONE)


def slot(at, weekdays=frozenset(), enabled=True, sound=5, ring_seconds=120):
    return AlarmSlot(enabled=enabled, time=at, weekdays=weekdays, sound=sound, ring_seconds=ring_seconds)


def ring_time(slots, now):
    ring = next_ring(slots, now, ZONE)
    return None if ring is None else ring.at.astimezone(ZONE)


@pytest.mark.parametrize(
    "slots, now, expected",
    [
        pytest.param([slot(time(7, 0)), slot(time(6, 30))], local(2026, 11, 26, 22, 0),
                     local(2026, 11, 27, 6, 30), id="the earlier of two slots"),
        pytest.param([slot(time(7, 0), WEEKDAYS)], local(2026, 11, 27, 8, 0),  # a Friday
                     local(2026, 11, 30, 7, 0), id="repeating slot skips unselected days"),
        pytest.param([slot(time(9, 0), WEEKEND)], local(2026, 11, 26, 8, 0),  # a Thursday
                     local(2026, 11, 28, 9, 0), id="weekend slot waits for Saturday"),
        pytest.param([slot(time(23, 0))], local(2026, 11, 26, 22, 0),
                     local(2026, 11, 26, 23, 0), id="one-off slot rings later today"),
        pytest.param([slot(time(6, 0))], local(2026, 11, 26, 22, 0),
                     local(2026, 11, 27, 6, 0), id="one-off slot rings tomorrow once today's time has passed"),
        pytest.param([slot(time(7, 0))], local(2026, 11, 26, 7, 0, 30),
                     local(2026, 11, 27, 7, 0), id="an alarm already ringing this minute is not served again"),
        pytest.param([slot(time(7, 0), enabled=False), slot(time(8, 0))], local(2026, 11, 26, 6, 0),
                     local(2026, 11, 26, 8, 0), id="switched-off slots never ring"),
        pytest.param([slot(time(7, 0), enabled=False)], local(2026, 11, 26, 6, 0),
                     None, id="nothing to ring"),
    ],
)
def test_next_ring(slots, now, expected):
    assert ring_time(slots, now) == expected


def test_rings_at_local_time_across_a_clock_change():
    # Clocks go forward on 2026-03-29: 07:00 that morning is 06:00 UTC, not 07:00.
    ring = next_ring([slot(time(7, 0))], local(2026, 3, 28, 22, 0), ZONE)
    assert ring.at == datetime(2026, 3, 29, 6, 0, tzinfo=UTC)


def test_carries_the_ringing_slot_settings():
    ring = next_ring([slot(time(7, 0), sound=9, ring_seconds=600)], local(2026, 11, 26, 6, 0), ZONE)
    assert (ring.slot, ring.sound, ring.ring_seconds) == (0, 9, 600)
