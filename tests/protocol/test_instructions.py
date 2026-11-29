from datetime import UTC, datetime, timedelta

from custom_components.hello_sense.protocol.alarm import Ring
from custom_components.hello_sense.protocol.instructions import device_instructions
from custom_components.hello_sense.protocol.wire.sense_pb2 import AudioCapture, DeviceInstructions, RingColour

NOW = datetime(2026, 11, 26, 6, 58, 20, 400_000, tzinfo=UTC)
RING = Ring(at=datetime(2026, 11, 26, 7, 0, tzinfo=UTC), alarm="wake", sound=9, ring_seconds=300)


def instructions(ring=RING, revision=1, colours=(RingColour.GREEN, RingColour.YELLOW)):
    return DeviceInstructions.FromString(device_instructions(ring, revision, colours, NOW))


def test_sends_the_next_alarm_as_a_countdown():
    alarm = instructions().alarm
    assert alarm.ring_offset_seconds == 99  # 07:00:00 - 06:58:20.4, rounded down
    assert alarm.ring_duration_seconds == 300
    assert alarm.ringtone_path == "/RINGTONE/NEW001.raw"
    assert alarm.start_time == int(RING.at.timestamp())
    assert alarm.end_time == int(RING.at.timestamp()) + 300


def test_rings_at_once_when_the_alarm_is_already_due():
    late = Ring(at=NOW - timedelta(seconds=3), alarm="wake", sound=9, ring_seconds=120)
    assert instructions(ring=late).alarm.ring_offset_seconds == 1


def test_acknowledgement_changes_with_every_alarm_change():
    # The Sense ignores an alarm whose acknowledgement it already holds, so an
    # unchanged acknowledgement would silently keep the old alarm.
    variants = [
        instructions(),
        instructions(revision=2),
        instructions(ring=Ring(at=RING.at, alarm="wake", sound=10, ring_seconds=300)),
        instructions(ring=Ring(at=RING.at, alarm="wake", sound=9, ring_seconds=600)),
        instructions(ring=Ring(at=RING.at + timedelta(days=1), alarm="wake", sound=9, ring_seconds=300)),
    ]
    acks = [v.alarm_ack for v in variants]
    assert len(set(acks)) == len(acks)
    assert all(0 < len(ack) <= 29 for ack in acks)


def test_cancels_the_alarm_the_sense_holds_when_nothing_should_ring():
    reply = instructions(ring=None)
    assert reply.alarm.ring_offset_seconds == -1
    # With an acknowledgement the Sense could take this for the alarm it
    # already holds and ignore the cancel.
    assert not reply.HasField("alarm_ack")


def test_sets_both_ring_colours():
    reply = instructions(colours=(RingColour.RED, RingColour.BLUE))
    assert (reply.ring_colour_lights_on, reply.ring_colour_lights_off) == (RingColour.RED, RingColour.BLUE)


def test_keeps_the_microphone_on():
    assert instructions().audio_capture.capture == AudioCapture.ON
