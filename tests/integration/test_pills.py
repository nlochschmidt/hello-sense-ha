from datetime import timedelta

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.hello_sense.const import DOMAIN
from tests.integration.sense_on_network import SenseOnTheNetwork, set_up_sense

PILL = "AAAA0000BBBB1111"
PARTNER_PILL = "CCCC2222DDDD3333"


def pill_offers(hass):
    return [flow for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN) if flow["context"]["source"] == "pill"]


async def add_pill(hass, sense, pill_id):
    await sense.relay_pill(pill_id)
    (offer,) = [f for f in pill_offers(hass) if f["context"]["unique_id"] == pill_id]
    await hass.config_entries.flow.async_configure(offer["flow_id"], {})
    await hass.async_block_till_done()


async def test_offers_a_pill_the_sense_relays_for_the_first_time(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.relay_pill(PILL)
    (offer,) = pill_offers(hass)
    assert offer["context"]["title_placeholders"] == {"name": "Pill 1111"}


async def test_offers_each_pill_once(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.relay_pill(PILL)
    await sense.relay_pill(PILL, moved=True)
    assert len(pill_offers(hass)) == 1


async def test_a_moving_pill_turns_moving_on_and_records_when(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await add_pill(hass, sense, PILL)
    assert hass.states.get("binary_sensor.pill_1111_moving").state == "off"

    await sense.relay_pill(PILL, moved=True)
    assert hass.states.get("binary_sensor.pill_1111_moving").state == "on"
    assert hass.states.get("sensor.pill_1111_last_movement").state not in ("unknown", "unavailable")


async def test_moving_turns_off_when_the_pill_stays_still(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await add_pill(hass, sense, PILL)
    await sense.relay_pill(PILL, moved=True)

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=91))
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.pill_1111_moving").state == "off"


async def test_reports_the_battery_from_the_hourly_heartbeat(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await add_pill(hass, sense, PILL)
    await sense.relay_pill(PILL, battery=64)
    assert hass.states.get("sensor.pill_1111_battery").state == "64"


async def test_tracks_a_partner_pill_separately(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await add_pill(hass, sense, PILL)
    await add_pill(hass, sense, PARTNER_PILL)
    await sense.relay_pill(PARTNER_PILL, moved=True)
    assert hass.states.get("binary_sensor.pill_1111_moving").state == "off"
    assert hass.states.get("binary_sensor.pill_3333_moving").state == "on"
