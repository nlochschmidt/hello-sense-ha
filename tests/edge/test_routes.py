"""The device edge over real HTTP, the way the Sense talks to it."""

import http.client
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.hello_sense.edge.server import EdgeServer
from custom_components.hello_sense.protocol.alarm import Ring
from custom_components.hello_sense.protocol.commands import stop_sleep_sound
from custom_components.hello_sense.protocol.wire.sense_pb2 import (
    ClockPacket,
    CommandBatch,
    DeviceInstructions,
    DeviceLog,
    PillPacket,
    PillUpload,
    RoomSample,
    SenseState,
    SensorUpload,
    SoundState,
)
from tests.edge.memory_backend import MemoryBackend
from tests.protocol.sense_device import KEY, device_accepts, device_signed, in_chunks

SENSE = "0123456789ABCDEF"


@pytest.fixture
def backend():
    return MemoryBackend(keys={SENSE: KEY})


@pytest.fixture
def edge(backend):
    server = EdgeServer(backend, host="127.0.0.1", port=0, poll_seconds=0.3)
    server.start()
    yield server
    server.stop()


@pytest.fixture
def sense(edge):
    connection = http.client.HTTPConnection("127.0.0.1", edge.port, timeout=5)
    yield connection
    connection.close()


def post(connection, path, payload, host="sense-in.hello.is", device=SENSE, key=KEY):
    body = in_chunks(device_signed(payload, key=key))
    connection.request("POST", path, body=body, headers={"Host": host, "X-Hello-Sense-Id": device}, encode_chunked=True)
    response = connection.getresponse()
    return response.status, response.read()


def now_minus(seconds):
    return int((datetime.now(UTC) - timedelta(seconds=seconds)).timestamp())


def test_answers_clock_requests_on_the_time_host(sense):
    status, body = post(sense, "/", ClockPacket(origin=5).SerializeToString(), host="time.hello.is")
    accepted, payload = device_accepts(KEY, body)
    assert (status, accepted, ClockPacket.FromString(payload).origin) == (200, True, 5)


def test_takes_readings_and_replies_with_the_next_alarm(sense, backend):
    backend.ring = Ring(at=datetime.now(UTC) + timedelta(hours=1), alarm="wake", sound=9, ring_seconds=120)
    upload = SensorUpload(device_id=SENSE, firmware_version=4513, samples=[RoomSample(unix_time=now_minus(20), temperature=2297)])
    status, body = post(sense, "/in/sense/batch", upload.SerializeToString())
    accepted, payload = device_accepts(KEY, body)
    assert (status, accepted) == (200, True)
    assert DeviceInstructions.FromString(payload).alarm.ringtone_path == "/RINGTONE/NEW001.raw"
    assert backend.sensor_reports[0].readings[0].temperature == pytest.approx(19.08)


def test_takes_pill_packets(sense, backend):
    upload = PillUpload(device_id=SENSE, packets=[PillPacket(pill_id="AAAA0000BBBB1111", encrypted_motion=b"x", received_at=now_minus(30))])
    status, body = post(sense, "/in/pill", upload.SerializeToString())
    assert (status, device_accepts(KEY, body)[0]) == (200, True)
    assert backend.pill_reports[0].sightings[0].moved


def test_takes_playback_state_and_echoes_it(sense, backend):
    state = SenseState(sense_id=SENSE, sound=SoundState(playing=True, file_path="/SLPTONES/ST006.RAW"))
    status, body = post(sense, "/in/sense/state", state.SerializeToString())
    assert SenseState.FromString(device_accepts(KEY, body)[1]) == state
    assert backend.sound_reports[0][1].playing


def test_turns_device_logs_into_events(sense, backend):
    log = DeviceLog(unix_time=now_minus(5), device_id=SENSE, text="{gesture: wave}", kind=DeviceLog.KEY_VALUE)
    status, _ = post(sense, "/logs", log.SerializeToString())
    assert status == 204
    assert [e.what for e in backend.events[0][1]] == ["wave"]


def test_hands_a_waiting_command_to_the_long_poll(sense, backend):
    backend.commands.put(stop_sleep_sound(command_id=3))
    status, body = post(sense, "/receive", b"", host="messeji.hello.is")
    (command,) = CommandBatch.FromString(device_accepts(KEY, body)[1]).commands
    assert (status, command.command_id) == (200, 3)


def test_ends_an_idle_long_poll_with_no_content(sense):
    status, _ = post(sense, "/receive", b"", host="messeji.hello.is")
    assert status == 204


def test_reads_a_body_sent_with_a_content_length(sense):
    body = device_signed(ClockPacket(origin=7).SerializeToString())
    sense.request("POST", "/", body=body, headers={"Host": "time.hello.is", "X-Hello-Sense-Id": SENSE})
    response = sense.getresponse()
    assert ClockPacket.FromString(device_accepts(KEY, response.read())[1]).origin == 7


def test_keeps_one_connection_open_across_requests(sense):
    # The Sense reuses its socket; a server that closes after each reply makes
    # every request fail once before a retry succeeds.
    for origin in (1, 2):
        status, _ = post(sense, "/", ClockPacket(origin=origin).SerializeToString(), host="time.hello.is")
        assert status == 200


def test_stopping_closes_the_connection_the_sense_holds_open(sense, edge):
    # A reload starts a new edge; a connection left open would keep feeding the
    # stopped one, and the Sense would never reconnect to the new one.
    post(sense, "/", ClockPacket(origin=1).SerializeToString(), host="time.hello.is")
    edge.stop()
    with pytest.raises((http.client.HTTPException, ConnectionError)):
        post(sense, "/", ClockPacket(origin=2).SerializeToString(), host="time.hello.is")


@pytest.mark.parametrize(
    "device, key",
    [pytest.param("FEDCBA9876543210", KEY, id="unknown sense"), pytest.param(SENSE, bytes(16), id="wrong key")],
)
def test_refuses_uploads_it_cannot_verify(sense, device, key):
    upload = SensorUpload(device_id=device, firmware_version=4513).SerializeToString()
    status, _ = post(sense, "/in/sense/batch", upload, device=device, key=key)
    assert status == 401
