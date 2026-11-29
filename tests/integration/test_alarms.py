from datetime import datetime, time, timedelta

import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.hello_sense.const import DOMAIN
from custom_components.hello_sense.protocol.wire.sense_pb2 import RingColour
from tests.integration.sense_on_network import SenseOnTheNetwork, sense_entry, set_up_sense

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


async def add_alarm(hass, entry, name):
    flow = await hass.config_entries.subentries.async_init((entry.entry_id, "alarm"), context={"source": "user"})
    result = await hass.config_entries.subentries.async_configure(flow["flow_id"], {"name": name})
    await hass.async_block_till_done()
    return result


async def set_days(hass, alarm, days):
    for day in WEEKDAYS:
        await call(hass, "switch", "turn_on" if day in days else "turn_off", f"switch.{alarm}_{day}")


async def set_alarm(hass, alarm, at, sound=None, minutes=None, days=(), on=True):
    await call(hass, "time", "set_value", f"time.{alarm}_time", time=at)
    if sound:
        await call(hass, "select", "select_option", f"select.{alarm}_sound", option=sound)
    if minutes:
        await call(hass, "number", "set_value", f"number.{alarm}_ring_duration", value=minutes)
    await set_days(hass, alarm, days)
    await call(hass, "switch", "turn_on" if on else "turn_off", f"switch.{alarm}")


def days_on(hass, alarm):
    return [day for day in WEEKDAYS if hass.states.get(f"switch.{alarm}_{day}").state == "on"]


def next_local(at: time) -> datetime:
    now = dt_util.now()
    candidate = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


async def test_a_new_alarm_gets_its_own_device_connected_via_the_sense(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Weekdays")
    devices = dr.async_get(hass)
    sense = devices.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    (alarm_id,) = entry.subentries
    alarm = devices.async_get_device_by_identifier((DOMAIN, alarm_id), entry.entry_id)
    assert (alarm.name, alarm.via_device_id) == ("Weekdays", sense.id)
    states = {entity_id: hass.states.get(entity_id).state for entity_id in (
        "switch.weekdays", "time.weekdays_time", "select.weekdays_sound", "number.weekdays_ring_duration", "select.weekdays_repeat",
    )}
    assert states == {
        "switch.weekdays": "off",
        "time.weekdays_time": "07:00:00",
        "select.weekdays_sound": "Dusk",
        "number.weekdays_ring_duration": "2",
        "select.weekdays_repeat": "Once",
    }


async def test_the_next_upload_tells_the_sense_when_to_ring_and_with_which_sound(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_alarm(hass, "wake", "07:00:00", sound="Milky Way", minutes=10)

    alarm = (await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)).alarm
    assert alarm.start_time == int(next_local(time(7, 0)).timestamp())
    assert alarm.ringtone_path == "/RINGTONE/NEW001.raw"
    assert alarm.ring_duration_seconds == 600
    assert dt_util.parse_datetime(hass.states.get("sensor.hello_sense_next_alarm").state) == next_local(time(7, 0))


async def test_the_sooner_alarm_rings_with_its_own_sound(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Early")
    await add_alarm(hass, entry, "Late")
    first, second = sorted([time(7, 0), time(6, 30)], key=next_local)
    await set_alarm(hass, "late", second.isoformat(), sound="Pulse")
    await set_alarm(hass, "early", first.isoformat(), sound="Sway")
    alarm = (await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)).alarm
    assert (alarm.start_time, alarm.ringtone_path) == (int(next_local(first).timestamp()), "/RINGTONE/ORG004.raw")
    assert hass.states.get("sensor.hello_sense_next_alarm").attributes["alarm"] == "Early"


async def test_repeat_days_limit_when_an_alarm_rings(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    tomorrow = (dt_util.now() + timedelta(days=1)).weekday()
    in_three_days = (dt_util.now() + timedelta(days=3)).weekday()
    an_hour_ago = (dt_util.now() - timedelta(hours=1)).time().replace(microsecond=0).isoformat()
    await set_alarm(hass, "wake", an_hour_ago, days=[WEEKDAYS[in_three_days]])
    reply = await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)
    ring = dt_util.as_local(dt_util.utc_from_timestamp(reply.alarm.start_time))
    assert ring.weekday() == in_three_days != tomorrow


@pytest.mark.parametrize(
    "days, repeat",
    [
        pytest.param([], "Once", id="no days"),
        pytest.param(WEEKDAYS, "Every day", id="every day"),
        pytest.param(WEEKDAYS[:5], "Weekdays", id="Monday to Friday"),
        pytest.param(WEEKDAYS[5:], "Weekends", id="Saturday and Sunday"),
        pytest.param(["monday", "wednesday"], "Custom", id="any other days"),
    ],
)
async def test_repeat_shows_the_preset_the_days_match(hass, tls, days, repeat):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_days(hass, "wake", days)
    assert hass.states.get("select.wake_repeat").state == repeat


@pytest.mark.parametrize(
    "repeat, days",
    [
        pytest.param("Once", [], id="once"),
        pytest.param("Every day", WEEKDAYS, id="every day"),
        pytest.param("Weekdays", WEEKDAYS[:5], id="weekdays"),
        pytest.param("Weekends", WEEKDAYS[5:], id="weekends"),
        pytest.param("Custom", ["monday", "wednesday"], id="custom keeps the days"),
    ],
)
async def test_choosing_a_repeat_sets_the_days(hass, tls, repeat, days):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_days(hass, "wake", ["monday", "wednesday"])
    await call(hass, "select", "select_option", "select.wake_repeat", option=repeat)
    assert days_on(hass, "wake") == days


async def test_cancels_the_alarm_when_every_alarm_is_off(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_alarm(hass, "wake", "07:00:00")
    await call(hass, "switch", "turn_off", "switch.wake")
    reply = await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)
    assert reply.alarm.ring_offset_seconds == -1
    assert hass.states.get("sensor.hello_sense_next_alarm").state == "unknown"


async def test_a_deleted_alarm_no_longer_rings(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_alarm(hass, "wake", "07:00:00")
    (alarm_id,) = entry.subentries
    hass.config_entries.async_remove_subentry(entry, alarm_id)
    await hass.async_block_till_done()
    reply = await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)
    assert reply.alarm.ring_offset_seconds == -1
    assert hass.states.get("switch.wake") is None


async def test_switching_an_alarm_off_and_on_again_reaches_the_sense(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_alarm(hass, "wake", "07:00:00")
    sense = SenseOnTheNetwork(hass, entry)
    before = (await sense.upload_readings(temperature=2297)).alarm_ack
    await call(hass, "switch", "turn_off", "switch.wake")
    await call(hass, "switch", "turn_on", "switch.wake")
    assert (await sense.upload_readings(temperature=2297)).alarm_ack != before


async def test_a_one_off_alarm_switches_itself_off_after_ringing(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Nap")
    soon = (dt_util.now() + timedelta(minutes=5)).replace(second=0, microsecond=0)
    await set_alarm(hass, "nap", soon.time().isoformat())
    async_fire_time_changed(hass, soon + timedelta(seconds=1))
    await hass.async_block_till_done()
    assert hass.states.get("switch.nap").state == "off"


async def test_alarm_settings_survive_a_restart(hass, tls):
    entry = await set_up_sense(hass, tls)
    await add_alarm(hass, entry, "Wake")
    await set_alarm(hass, "wake", "06:45:00", sound="Echo", minutes=5, days=WEEKDAYS[5:])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("switch.wake").state == "on"
    assert hass.states.get("time.wake_time").state == "06:45:00"
    assert hass.states.get("select.wake_sound").state == "Echo"
    assert float(hass.states.get("number.wake_ring_duration").state) == 5
    assert hass.states.get("select.wake_repeat").state == "Weekends"


async def test_upgrading_removes_the_old_alarm_slots(hass, tls, hass_storage):
    entry = sense_entry(tls, version=1)
    entry.add_to_hass(hass)
    hass_storage[f"hello_sense.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"hello_sense.{entry.entry_id}",
        "data": {
            "slots": [{"enabled": False, "time": "07:00:00", "weekdays": [], "sound": 5, "ring_minutes": 2}],
            "colours": ["green", "green"],
            "sleep_sound": "Rainfall",
            "sleep_volume": 50,
            "sleep_minutes": 0,
            "revision": 0,
        },
    }
    entities = er.async_get(hass)
    entities.async_get_or_create("switch", DOMAIN, f"{entry.entry_id}_alarm_1", config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entities.async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_alarm_1") is None
    assert entry.version == 2


async def test_ring_colours_follow_home_assistant(hass, tls):
    entry = await set_up_sense(hass, tls)
    await call(hass, "select", "select_option", "select.hello_sense_color_on_gesture_in_bright_conditions", option="red")
    await call(hass, "select", "select_option", "select.hello_sense_color_on_gesture_in_dark_conditions", option="blue")
    reply = await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)
    assert (reply.ring_colour_lights_on, reply.ring_colour_lights_off) == (RingColour.RED, RingColour.BLUE)
