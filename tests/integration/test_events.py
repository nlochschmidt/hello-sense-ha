from tests.integration.sense_on_network import SenseOnTheNetwork, set_up_sense


def last_event(hass, entity_id):
    return hass.states.get(entity_id).attributes["event_type"]


async def test_a_wave_fires_a_gesture_event(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.log_events("{gesture: wave}")
    assert last_event(hass, "event.hello_sense_gesture") == "wave"


async def test_a_hold_fires_a_gesture_event(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.log_events("{gesture: hold}")
    assert last_event(hass, "event.hello_sense_gesture") == "hold"


async def test_alarm_ringing_and_dismissed_fire_alarm_events(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.log_events("{alarm: ring}")
    assert last_event(hass, "event.hello_sense_alarm") == "ringing"
    await sense.log_events("{alarm: dismissed}")
    assert last_event(hass, "event.hello_sense_alarm") == "dismissed"


async def test_an_alarm_that_rang_out_fires_finished(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.report_sound(playing=False, file_path="/RINGTONE/NEW001.raw")
    assert last_event(hass, "event.hello_sense_alarm") == "finished"
