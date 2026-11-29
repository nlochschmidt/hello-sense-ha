"""A Sense talking to the running integration over its real ports."""

import http.client
from datetime import UTC, datetime, timedelta

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hello_sense.const import (
    CONF_AES_KEY,
    CONF_CERTIFICATE,
    CONF_CLOCK_PORT,
    CONF_PRIVATE_KEY,
    CONF_TLS_PORT,
    DOMAIN,
)
from custom_components.hello_sense.protocol.wire.sense_pb2 import (
    DeviceInstructions,
    DeviceLog,
    PillPacket,
    PillUpload,
    RoomSample,
    SenseState,
    SensorUpload,
    SoundState,
)
from tests.protocol.sense_device import device_accepts, device_signed, in_chunks

KEY_HEX = "00112233445566778899aabbccddeeff"
KEY = bytes.fromhex(KEY_HEX)
SENSE_ID = "0123456789ABCDEF"


def sense_entry(tls, version=2):
    return MockConfigEntry(
        domain=DOMAIN,
        title="Hello Sense",
        unique_id=KEY_HEX,
        version=version,
        data={
            CONF_AES_KEY: KEY_HEX,
            CONF_CERTIFICATE: tls.certificate_pem,
            CONF_PRIVATE_KEY: tls.private_key_pem,
            CONF_TLS_PORT: 0,
            CONF_CLOCK_PORT: 0,
        },
    )


async def set_up_sense(hass, tls):
    entry = sense_entry(tls)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class SenseOnTheNetwork:
    """Speaks plain HTTP to the clock port, which routes every path the same way
    as the TLS port; TLS itself is covered by the edge tests."""

    def __init__(self, hass, entry, device_id=SENSE_ID):
        self.hass = hass
        self.entry = entry
        self.device_id = device_id

    @property
    def port(self):
        # Adding or removing an alarm reloads the integration, which binds a new port.
        return self.entry.runtime_data.clock_port

    async def post(self, path, payload, host="sense-in.hello.is"):
        def send():
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
            body = in_chunks(device_signed(payload, key=KEY))
            connection.request("POST", path, body=body, headers={"Host": host, "X-Hello-Sense-Id": self.device_id}, encode_chunked=True)
            response = connection.getresponse()
            result = response.status, response.read()
            connection.close()
            return result

        status, body = await self.hass.async_add_executor_job(send)
        await self.hass.async_block_till_done()
        return status, body

    async def upload_readings(self, **raw):
        sample = RoomSample(unix_time=_seconds_ago(20), **raw)
        status, body = await self.post("/in/sense/batch", SensorUpload(device_id=self.device_id, firmware_version=4513, samples=[sample]).SerializeToString())
        assert status == 200
        return DeviceInstructions.FromString(device_accepts(KEY, body)[1])

    async def relay_pill(self, pill_id, moved=False, battery=None):
        packet = PillPacket(pill_id=pill_id, received_at=_seconds_ago(5))
        if moved:
            packet.encrypted_motion = b"\x00" * 18
        if battery is not None:
            packet.battery_percent = battery
        status, _ = await self.post("/in/pill", PillUpload(device_id=self.device_id, packets=[packet]).SerializeToString())
        assert status == 200

    async def report_sound(self, **sound):
        status, _ = await self.post("/in/sense/state", SenseState(sense_id=self.device_id, sound=SoundState(**sound)).SerializeToString())
        assert status == 200

    async def log_events(self, text):
        log = DeviceLog(unix_time=_seconds_ago(5), device_id=self.device_id, text=text, kind=DeviceLog.KEY_VALUE)
        status, _ = await self.post("/logs", log.SerializeToString())
        assert status == 204

    async def poll_commands(self):
        return await self.post("/receive", b"", host="messeji.hello.is")


def _seconds_ago(seconds):
    return int((datetime.now(UTC) - timedelta(seconds=seconds)).timestamp())
