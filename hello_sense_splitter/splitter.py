"""Shares port 443 between the Hello Sense and an existing reverse proxy.

The Sense's TLS handshake cannot pass through a modern proxy, and it carries no
hostname to route by. Its ClientHello is distinctive, though, so this looks at
the first TLS record of each connection, without decrypting anything: an exact
match with the Sense's goes to the integration, everything else to the proxy.
Both get the connection byte for byte, including the bytes already read.
"""

import asyncio
import json
import logging
import struct
import sys

_LOGGER = logging.getLogger("hello_sense_splitter")

_HANDSHAKE_RECORD = 0x16
_CLIENT_HELLO = 0x01
_TLS_1_2 = b"\x03\x03"
_SENSE_CIPHERS = struct.pack(">H", 0xC014)
# The single extension the Sense sends: signature_algorithms, listing
# SHA1 with RSA, DSA, ECDSA and SHA256 with RSA, ECDSA.
_SENSE_EXTENSIONS = bytes.fromhex("000d000c000a02010202020304010403")
# How long to wait for a client to finish its first record before giving up and
# handing what arrived to the proxy.
_HELLO_SECONDS = 5


def is_sense_hello(data: bytes) -> bool:
    """Whether `data` starts with exactly the Sense's ClientHello record."""
    try:
        if data[0] != _HANDSHAKE_RECORD:
            return False
        record_length = struct.unpack(">H", data[3:5])[0]
        hello = data[5 : 5 + record_length]
        if len(hello) != record_length or hello[0] != _CLIENT_HELLO:
            return False
        if int.from_bytes(hello[1:4], "big") != record_length - 4:
            return False
        if hello[4:6] != _TLS_1_2:
            return False
        at = 6 + 32  # after version and random
        if hello[at] != 0:  # session id
            return False
        at += 1
        cipher_length = struct.unpack(">H", hello[at : at + 2])[0]
        if hello[at + 2 : at + 2 + cipher_length] != _SENSE_CIPHERS:
            return False
        at += 2 + cipher_length
        if hello[at : at + 2] != b"\x01\x00":  # null compression only
            return False
        at += 2
        extension_length = struct.unpack(">H", hello[at : at + 2])[0]
        return hello[at + 2 :] == _SENSE_EXTENSIONS and extension_length == len(_SENSE_EXTENSIONS)
    except (IndexError, struct.error):
        return False


class Splitter:
    def __init__(self, sense: tuple[str, int], other: tuple[str, int]) -> None:
        self.sense = sense
        self.other = other
        self._server: asyncio.Server | None = None

    async def start(self, host: str | None, port: int) -> int:
        self._server = await asyncio.start_server(self._connection, host, port)
        return self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server:
            self._server.close()
            await self._server.wait_closed()

    async def _connection(self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter) -> None:
        first = await _first_record(client_reader)
        target = self.sense if is_sense_hello(first) else self.other
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(*target)
        except OSError as err:
            _LOGGER.warning("Cannot reach %s:%s: %s", *target, err)
            client_writer.close()
            return
        upstream_writer.write(first)
        await asyncio.gather(
            _pipe(client_reader, upstream_writer),
            _pipe(upstream_reader, client_writer),
        )


async def _first_record(reader: asyncio.StreamReader) -> bytes:
    """The first TLS record, or whatever arrived before it was clearly not one."""
    data = b""
    try:
        async with asyncio.timeout(_HELLO_SECONDS):
            while len(data) < 5:
                chunk = await reader.read(5 - len(data))
                if not chunk:
                    return data
                data += chunk
                if data[0] != _HANDSHAKE_RECORD:
                    return data
            wanted = 5 + struct.unpack(">H", data[3:5])[0]
            while len(data) < wanted:
                chunk = await reader.read(wanted - len(data))
                if not chunk:
                    break
                data += chunk
    except TimeoutError:
        pass
    return data


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while chunk := await reader.read(65536):
            writer.write(chunk)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


async def _main(options_path: str) -> None:
    with open(options_path) as file:
        options = json.load(file)
    splitter = Splitter(
        sense=(options["sense_host"], options["sense_port"]),
        other=(options["proxy_host"], options["proxy_port"]),
    )
    # Every address, IPv6 included: browsers reach the host by a name that may resolve to IPv6 first.
    port = await splitter.start(None, options["listen_port"])
    _LOGGER.info("Splitting port %s: the Sense to %s:%s, everything else to %s:%s", port, *splitter.sense, *splitter.other)
    await asyncio.Event().wait()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(_main(sys.argv[1] if len(sys.argv) > 1 else "/data/options.json"))
