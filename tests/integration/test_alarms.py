from datetime import datetime, time, timedelta

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.hello_sense.protocol.wire.sense_pb2 import RingColour
from tests.integration.sense_on_network import SenseOnTheNetwork, set_up_sense

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


async def set_slot(hass, slot, at, sound=None, minutes=None, days=None, on=True):
    prefix = f"hello_sense_alarm_{slot}"
    await call(hass, "time", "set_value", f"time.{prefix}_time", time=at)
    if sound:
        await call(hass, "select", "select_option", f"select.{prefix}_sound", option=sound)
    if minutes:
        await call(hass, "number", "set_value", f"number.{prefix}_ring_duration", value=minutes)
    for day in WEEKDAYS:
        await call(hass, "switch", "turn_on" if days and day in days else "turn_off", f"switch.{prefix}_{day}")
    await call(hass, "switch", "turn_on" if on else "turn_off", f"switch.{prefix}")


def next_local(at: time) -> datetime:
    now = dt_util.now()
    candidate = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


async def test_the_next_upload_tells_the_sense_when_to_ring_and_with_which_sound(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await set_slot(hass, 1, "07:00:00", sound="Milky Way", minutes=10)

    alarm = (await sense.upload_readings(temperature=2297)).alarm
    assert alarm.start_time == int(next_local(time(7, 0)).timestamp())
    assert alarm.ringtone_path == "/RINGTONE/NEW001.raw"
    assert alarm.ring_duration_seconds == 600
    assert dt_util.parse_datetime(hass.states.get("sensor.hello_sense_next_alarm").state) == next_local(time(7, 0))


async def test_the_sooner_slot_rings_with_its_own_sound(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    first, second = sorted([time(7, 0), time(6, 30)], key=next_local)
    await set_slot(hass, 1, second.isoformat(), sound="Pulse")
    await set_slot(hass, 2, first.isoformat(), sound="Sway")
    alarm = (await sense.upload_readings(temperature=2297)).alarm
    assert (alarm.start_time, alarm.ringtone_path) == (int(next_local(first).timestamp()), "/RINGTONE/ORG004.raw")


async def test_repeat_days_limit_when_a_slot_rings(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    tomorrow = (dt_util.now() + timedelta(days=1)).weekday()
    in_three_days = (dt_util.now() + timedelta(days=3)).weekday()
    await set_slot(hass, 1, (dt_util.now() - timedelta(hours=1)).time().replace(microsecond=0).isoformat(), days=[WEEKDAYS[in_three_days]])
    ring = dt_util.as_local(dt_util.utc_from_timestamp((await sense.upload_readings(temperature=2297)).alarm.start_time))
    assert ring.weekday() == in_three_days != tomorrow


async def test_cancels_the_alarm_when_every_slot_is_off(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await set_slot(hass, 1, "07:00:00")
    await call(hass, "switch", "turn_off", "switch.hello_sense_alarm_1")
    reply = await sense.upload_readings(temperature=2297)
    assert reply.alarm.ring_offset_seconds == -1
    assert hass.states.get("sensor.hello_sense_next_alarm").state == "unknown"


async def test_switching_a_slot_off_and_on_again_reaches_the_sense(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await set_slot(hass, 1, "07:00:00")
    before = (await sense.upload_readings(temperature=2297)).alarm_ack
    await call(hass, "switch", "turn_off", "switch.hello_sense_alarm_1")
    await call(hass, "switch", "turn_on", "switch.hello_sense_alarm_1")
    assert (await sense.upload_readings(temperature=2297)).alarm_ack != before


async def test_a_one_off_slot_switches_itself_off_after_ringing(hass, tls):
    await set_up_sense(hass, tls)
    soon = (dt_util.now() + timedelta(minutes=5)).replace(second=0, microsecond=0)
    await set_slot(hass, 1, soon.time().isoformat())
    async_fire_time_changed(hass, soon + timedelta(seconds=1))
    await hass.async_block_till_done()
    assert hass.states.get("switch.hello_sense_alarm_1").state == "off"


async def test_alarm_settings_survive_a_restart(hass, tls):
    entry = await set_up_sense(hass, tls)
    await set_slot(hass, 2, "06:45:00", sound="Echo", minutes=5)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("switch.hello_sense_alarm_2").state == "on"
    assert hass.states.get("time.hello_sense_alarm_2_time").state == "06:45:00"
    assert hass.states.get("select.hello_sense_alarm_2_sound").state == "Echo"
    assert float(hass.states.get("number.hello_sense_alarm_2_ring_duration").state) == 5


async def test_ring_colours_follow_home_assistant(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await call(hass, "select", "select_option", "select.hello_sense_ring_colour_lights_on", option="red")
    await call(hass, "select", "select_option", "select.hello_sense_ring_colour_lights_off", option="blue")
    reply = await sense.upload_readings(temperature=2297)
    assert (reply.ring_colour_lights_on, reply.ring_colour_lights_off) == (RingColour.RED, RingColour.BLUE)
