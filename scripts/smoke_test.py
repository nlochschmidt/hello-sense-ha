"""Smoke test: the integration inside a real Home Assistant container.

Starts Home Assistant in Docker with this repository's integration, completes
onboarding, the integration's setup and an alarm through Home Assistant's own API,
then plays a Sense session against it (clock sync over HTTP, readings over TLS with
the Sense's handshake, a pill, a gesture) and checks the entity states.

Uses high ports and a generated key and certificate; it never talks to a real
Sense.

    .venv/bin/python scripts/smoke_test.py
"""

import asyncio
import http.client
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import aiohttp
from tlslite import HandshakeSettings, TLSConnection

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.hello_sense.protocol.wire.sense_pb2 import (  # noqa: E402
    ClockPacket,
    DeviceLog,
    PillPacket,
    PillUpload,
    RoomSample,
    SensorUpload,
)
from tests.edge.test_tls import credentials  # noqa: E402
from tests.protocol.sense_device import device_accepts, device_signed, in_chunks  # noqa: E402

IMAGE = "ghcr.io/home-assistant/home-assistant:2026.10.4"
CONTAINER = "hello-sense-smoke"
HA_PORT, TLS_PORT, CLOCK_PORT = 18123, 19443, 19080
KEY_HEX = "8899aabbccddeeff0011223344556677"
KEY = bytes.fromhex(KEY_HEX)
SENSE_ID = "0123456789ABCDEF"
PILL_ID = "AAAA0000BBBB1111"


def main() -> None:
    config = Path(tempfile.mkdtemp(prefix="hello-sense-smoke-"))
    shutil.copytree(ROOT / "custom_components" / "hello_sense", config / "custom_components" / "hello_sense")
    (config / "configuration.yaml").write_text("default_config:\nlogger:\n  logs:\n    custom_components.hello_sense: debug\n")
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    subprocess.run(
        [
            "docker", "run", "-d", "--name", CONTAINER,
            "-p", f"127.0.0.1:{HA_PORT}:8123", "-p", f"127.0.0.1:{TLS_PORT}:9443", "-p", f"127.0.0.1:{CLOCK_PORT}:9080",
            "-v", f"{config}:/config", IMAGE,
        ],
        check=True, capture_output=True,
    )
    try:
        token = onboard()
        add_alarm(token, set_up_integration(token))
        play_a_sense_session()
        time.sleep(2)
        check_states(token)
        print("SMOKE TEST PASSED")
    except Exception:
        print(subprocess.run(["docker", "logs", "--tail", "60", CONTAINER], capture_output=True, text=True).stderr)
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
        shutil.rmtree(config, ignore_errors=True)


def request(method, path, body=None, token=None, form=False):
    connection = http.client.HTTPConnection("127.0.0.1", HA_PORT, timeout=60)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if form:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        payload = "&".join(f"{k}={v}" for k, v in body.items())
    else:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body) if body is not None else None
    connection.request(method, path, body=payload, headers=headers)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, json.loads(data) if data else None


def onboard() -> str:
    deadline = time.time() + 300
    while True:
        try:
            status, _ = request("GET", "/api/onboarding")
            if status == 200:
                break
        except (ConnectionError, OSError, http.client.HTTPException):
            pass
        if time.time() > deadline:
            raise TimeoutError("Home Assistant did not start")
        time.sleep(3)
    client_id = f"http://127.0.0.1:{HA_PORT}/"
    status, user = request("POST", "/api/onboarding/users", {
        "client_id": client_id, "name": "Smoke", "username": "smoke", "password": "smoke-test-only", "language": "en",
    })
    assert status == 200, user
    status, tokens = request("POST", "/auth/token", {
        "grant_type": "authorization_code", "code": user["auth_code"], "client_id": client_id,
    }, form=True)
    assert status == 200, tokens
    return tokens["access_token"]


def set_up_integration(token: str) -> str:
    tls = credentials()
    status, flow = request("POST", "/api/config/config_entries/flow", {"handler": "hello_sense"}, token)
    assert status == 200, flow
    status, result = request("POST", f"/api/config/config_entries/flow/{flow['flow_id']}", {
        "aes_key": KEY_HEX,
        "certificate": tls.certificate_pem,
        "private_key": tls.private_key_pem,
        "tls_port": 9443,
        "clock_port": 9080,
    }, token)
    assert status == 200 and result["type"] == "create_entry", result
    time.sleep(5)
    return result["result"]["entry_id"]


def add_alarm(token: str, entry_id: str) -> None:
    status, flow = request("POST", "/api/config/config_entries/subentries/flow", {"handler": [entry_id, "alarm"]}, token)
    assert status == 200, flow
    status, result = request("POST", f"/api/config/config_entries/subentries/flow/{flow['flow_id']}", {"name": "Wake"}, token)
    assert status == 200 and result["type"] == "create_entry", result
    time.sleep(5)


def seconds_ago(seconds):
    return int((datetime.now(UTC) - timedelta(seconds=seconds)).timestamp())


def play_a_sense_session() -> None:
    # Clock sync: plain HTTP, as the Sense does it.
    clock = http.client.HTTPConnection("127.0.0.1", CLOCK_PORT, timeout=15)
    body = device_signed(ClockPacket(origin=1).SerializeToString(), key=KEY)
    clock.request("POST", "/", body=in_chunks(body), headers={"Host": "time.hello.is", "X-Hello-Sense-Id": SENSE_ID}, encode_chunked=True)
    response = clock.getresponse()
    assert response.status == 200 and device_accepts(KEY, response.read())[0], "clock sync failed"

    # Everything else over TLS, offering only the Sense's cipher.
    settings = HandshakeSettings()
    settings.cipherNames, settings.macNames, settings.keyExchangeNames = ["aes256"], ["sha"], ["ecdhe_rsa"]
    settings.maxVersion = (3, 3)
    tls = TLSConnection(socket.create_connection(("127.0.0.1", TLS_PORT), timeout=15))
    tls.handshakeClientCert(settings=settings)
    assert tls.session.cipherSuite == 0xC014

    def post(path, payload, host="sense-in.hello.is"):
        body = device_signed(payload, key=KEY)
        tls.write(f"POST {path} HTTP/1.1\r\nHost: {host}\r\nX-Hello-Sense-Id: {SENSE_ID}\r\nTransfer-Encoding: chunked\r\n\r\n".encode())
        for chunk in in_chunks(body):
            tls.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
        tls.write(b"0\r\n\r\n")
        reply = tls.read()
        assert reply.startswith(b"HTTP/1.1 2"), reply[:40]

    post("/in/sense/batch", SensorUpload(device_id=SENSE_ID, firmware_version=4513, samples=[
        RoomSample(unix_time=seconds_ago(20), temperature=2297, humidity=3186, light=1583, dust=669, sound_peak=45369),
    ]).SerializeToString())
    post("/in/pill", PillUpload(device_id=SENSE_ID, packets=[
        PillPacket(pill_id=PILL_ID, battery_percent=80, received_at=seconds_ago(5)),
    ]).SerializeToString())
    post("/logs", DeviceLog(unix_time=seconds_ago(3), device_id=SENSE_ID, text="{gesture: wave}", kind=DeviceLog.KEY_VALUE).SerializeToString())
    tls.close()


def check_states(token: str) -> None:
    status, temperature = request("GET", "/api/states/sensor.hello_sense_temperature", token=token)
    assert status == 200 and abs(float(temperature["state"]) - 19.08) < 0.01, temperature
    status, gesture = request("GET", "/api/states/event.hello_sense_gesture", token=token)
    assert status == 200 and gesture["attributes"]["event_type"] == "wave", gesture
    flows = asyncio.run(flows_in_progress(token))
    assert any(f["context"].get("unique_id") == PILL_ID for f in flows), flows
    for entity in ("time.wake_time", "select.wake_repeat", "media_player.hello_sense_sleep_sounds", "sensor.hello_sense_next_alarm"):
        status, state = request("GET", f"/api/states/{entity}", token=token)
        assert status == 200, entity
    print("temperature", temperature["state"], "| gesture", gesture["attributes"]["event_type"], "| pill offered")


async def flows_in_progress(token: str) -> list[dict]:
    async with aiohttp.ClientSession() as session, session.ws_connect(f"http://127.0.0.1:{HA_PORT}/api/websocket") as ws:
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": token})
        await ws.receive_json()
        await ws.send_json({"id": 1, "type": "config_entries/flow/progress"})
        return (await ws.receive_json())["result"]


if __name__ == "__main__":
    main()
