from custom_components.hello_sense.protocol.wire.sense_pb2 import CommandBatch
from tests.integration.sense_on_network import KEY, SenseOnTheNetwork, set_up_sense
from tests.protocol.sense_device import device_accepts

PLAYER = "media_player.hello_sense_sleep_sounds"


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


async def next_command(sense):
    status, body = await sense.poll_commands()
    assert status == 200
    (command,) = CommandBatch.FromString(device_accepts(KEY, body)[1]).commands
    return command


async def test_playing_sends_the_chosen_sound_with_the_sleep_timer(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await call(hass, "media_player", "select_source", PLAYER, source="White Noise")
    await call(hass, "number", "set_value", "number.hello_sense_sleep_timer", value=30)
    await call(hass, "media_player", "media_play", PLAYER)

    play = (await next_command(sense)).play
    assert (play.file_path, play.duration_seconds) == ("/SLPTONES/ST007.RAW", 1800)


async def test_volume_is_sent_with_the_sound(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await call(hass, "media_player", "volume_set", PLAYER, volume_level=0.5)
    await call(hass, "media_player", "media_play", PLAYER)
    assert (await next_command(sense)).play.volume_percent == 83


async def test_stopping_sends_stop(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await call(hass, "media_player", "media_stop", PLAYER)
    assert (await next_command(sense)).HasField("stop")


async def test_shows_what_the_sense_reports_playing(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await sense.report_sound(playing=True, file_path="/SLPTONES/ST004.RAW", volume_percent=83)
    state = hass.states.get(PLAYER)
    assert (state.state, state.attributes["source"]) == ("playing", "Fireside")

    # A wave stops playback on the Sense, which reports the silence.
    await sense.report_sound(playing=False)
    assert hass.states.get(PLAYER).state == "idle"


async def test_a_sense_that_was_not_listening_gets_only_the_latest_command(hass, tls):
    sense = SenseOnTheNetwork(hass, await set_up_sense(hass, tls))
    await call(hass, "media_player", "media_play", PLAYER)
    await call(hass, "media_player", "media_stop", PLAYER)
    assert (await next_command(sense)).HasField("stop")
    status, _ = await sense.poll_commands()
    assert status == 204
