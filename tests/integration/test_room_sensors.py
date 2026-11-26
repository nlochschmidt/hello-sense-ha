import pytest

from tests.integration.sense_on_network import SenseOnTheNetwork, set_up_sense


async def test_shows_the_room_readings_the_sense_uploads(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.upload_readings(temperature=2297, humidity=3186, light=1583, dust=669, sound_peak=45369)

    assert float(hass.states.get("sensor.hello_sense_temperature").state) == pytest.approx(19.08)
    assert float(hass.states.get("sensor.hello_sense_humidity").state) == pytest.approx(40.44, abs=0.01)
    assert float(hass.states.get("sensor.hello_sense_illuminance").state) == pytest.approx(6.04, abs=0.01)
    assert float(hass.states.get("sensor.hello_sense_particulates").state) == pytest.approx(115.7, abs=0.1)
    assert float(hass.states.get("sensor.hello_sense_sound_level").state) == pytest.approx(29.31, abs=0.01)


async def test_room_sensors_are_unknown_until_the_first_upload(hass, tls):
    await set_up_sense(hass, tls)
    assert hass.states.get("sensor.hello_sense_temperature").state == "unknown"


async def test_remembers_which_sense_it_belongs_to_after_the_first_upload(hass, tls):
    entry = await set_up_sense(hass, tls)
    await SenseOnTheNetwork(hass, entry).upload_readings(temperature=2297)
    # Another device signing with the same key is refused once the Sense is known.
    status, _ = await SenseOnTheNetwork(hass, entry, device_id="FEDCBA9876543210").post("/in/sense/files", b"")
    assert status == 401
