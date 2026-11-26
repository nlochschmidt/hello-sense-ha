"""The splitter between real sockets: who gets which connection, byte for byte."""

import asyncio

import pytest

from hello_sense_splitter.splitter import Splitter
from tests.splitter.hellos import modern_hello, sense_hello


class Recorder:
    """A backend that records what arrives and answers with its own name."""

    def __init__(self, name: bytes):
        self.name = name
        self.received = bytearray()
        self.server = None

    async def start(self):
        self.server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def _serve(self, reader, writer):
        self.received += await reader.read(65536)
        writer.write(self.name)
        await writer.drain()
        writer.close()


@pytest.fixture
async def split():
    sense, proxy = Recorder(b"sense"), Recorder(b"proxy")
    splitter = Splitter(sense=("127.0.0.1", await sense.start()), other=("127.0.0.1", await proxy.start()))
    port = await splitter.start("127.0.0.1", 0)
    yield port, sense, proxy
    await splitter.stop()
    sense.server.close()
    proxy.server.close()


async def connect_and_send(port, *chunks):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    for chunk in chunks:
        writer.write(chunk)
        await writer.drain()
        await asyncio.sleep(0.05)
    answer = await asyncio.wait_for(reader.read(100), 2)
    writer.close()
    return answer


async def test_sends_the_sense_to_the_integration_unchanged(split):
    port, sense, _ = split
    assert await connect_and_send(port, sense_hello()) == b"sense"
    assert bytes(sense.received) == sense_hello()


async def test_passes_everything_else_to_the_proxy_unchanged(split):
    port, _, proxy = split
    hello = modern_hello()
    assert await connect_and_send(port, hello) == b"proxy"
    assert bytes(proxy.received) == hello


async def test_recognises_a_hello_split_across_packets(split):
    port, sense, _ = split
    hello = sense_hello()
    assert await connect_and_send(port, hello[:7], hello[7:]) == b"sense"


async def test_passes_on_traffic_that_is_not_tls(split):
    port, _, proxy = split
    request = b"GET / HTTP/1.1\r\nHost: x\r\n\r\n"
    assert await connect_and_send(port, request) == b"proxy"
    assert bytes(proxy.received) == request
