"""The reply to each upload: the only moment the server can instruct the Sense."""

from datetime import datetime

from .alarm import Ring
from .catalog import ringtone_path
from .wire.sense_pb2 import AlarmInstruction, AudioCapture, DeviceInstructions


def device_instructions(
    ring: Ring | None,
    revision: int,
    colours: tuple[int, int],
    now: datetime,
) -> bytes:
    """Build the reply payload (unsigned).

    `revision` must change whenever the alarm slots change, so a slot switched
    off and back on reaches the Sense again; `colours` are the ring colours for
    lights on and lights off.
    """
    lights_on, lights_off = colours
    reply = DeviceInstructions(
        ring_colour_lights_on=lights_on,
        ring_colour_lights_off=lights_off,
        audio_capture=AudioCapture(capture=AudioCapture.ON),
    )
    if ring is None:
        # A Sense that is sent no alarm keeps the last one it was given.
        reply.alarm.CopyFrom(AlarmInstruction(ring_offset_seconds=-1))
    else:
        start = int(ring.at.timestamp())
        # Measured from the exact time, not the minute, or the Sense rings late
        # by however far into the minute this request arrived.
        offset = int((ring.at - now).total_seconds())
        reply.alarm.CopyFrom(
            AlarmInstruction(
                start_time=start,
                end_time=start + ring.ring_seconds,
                ringtone_id=ring.sound,
                ring_offset_seconds=max(offset, 1),
                ring_duration_seconds=ring.ring_seconds,
                ringtone_path=ringtone_path(ring.sound),
            )
        )
        reply.alarm_ack = f"{start}.{ring.sound}.{ring.ring_seconds}.{revision}"
    return reply.SerializeToString()
