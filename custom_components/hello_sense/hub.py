"""The running integration for one Sense: its edge servers and its live state.

The edge calls in from its own threads; everything that touches Home Assistant
is handed to the event loop.
"""

import logging
import queue
from collections.abc import Callable
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import CONF_AES_KEY, CONF_CERTIFICATE, CONF_CLOCK_PORT, CONF_DEVICE_ID, CONF_PRIVATE_KEY, CONF_TLS_PORT
from .edge.server import EdgeServer
from .edge.tls import TlsCredentials, tls_edge_server
from .pills import pill_tracker
from .protocol.alarm import Ring
from .protocol.readings import RoomReading
from .protocol.uploads import DeviceEvent, PillReport, SensorReport, SoundReport
from .protocol.wire.sense_pb2 import RingColour

_LOGGER = logging.getLogger(__name__)


class SenseHub:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._key = bytes.fromhex(entry.data[CONF_AES_KEY])
        self.device_id: str | None = entry.data.get(CONF_DEVICE_ID)
        self.reading: RoomReading | None = None
        self.sound: SoundReport | None = None
        self._commands: queue.Queue[bytes] = queue.Queue()
        self._servers: list[EdgeServer] = []

    # -- lifecycle ---------------------------------------------------------

    async def async_start(self) -> None:
        await self.hass.async_add_executor_job(self._start_servers)

    async def async_stop(self) -> None:
        await self.hass.async_add_executor_job(self._stop_servers)

    def _start_servers(self) -> None:
        data = self.entry.data
        credentials = TlsCredentials(data[CONF_CERTIFICATE], data[CONF_PRIVATE_KEY])
        self._servers = [
            tls_edge_server(self, credentials, host="0.0.0.0", port=data[CONF_TLS_PORT]),
            EdgeServer(self, host="0.0.0.0", port=data[CONF_CLOCK_PORT]),
        ]
        for server in self._servers:
            server.start()

    def _stop_servers(self) -> None:
        for server in self._servers:
            server.stop()

    @property
    def tls_port(self) -> int:
        return self._servers[0].port

    @property
    def clock_port(self) -> int:
        return self._servers[1].port

    def signal(self, topic: str) -> str:
        return f"hello_sense_{self.entry.entry_id}_{topic}"

    # -- called from the edge's threads -------------------------------------

    def key_for(self, device_id: str) -> bytes | None:
        if self.device_id is not None and device_id != self.device_id:
            return None
        return self._key

    def readings_received(self, report: SensorReport) -> None:
        self._on_loop(self._apply_readings, report)

    def pills_received(self, report: PillReport) -> None:
        self._on_loop(self._apply_pills, report)

    def sound_changed(self, device_id: str, report: SoundReport) -> None:
        self._on_loop(self._apply_sound, device_id, report)

    def events_received(self, device_id: str, events: list[DeviceEvent]) -> None:
        self._on_loop(self._apply_events, device_id, events)

    def instructions_for(self, device_id: str, now: datetime) -> tuple[Ring | None, int, tuple[int, int]]:
        return None, 0, (RingColour.GREEN, RingColour.GREEN)

    def next_command(self, device_id: str, timeout: float) -> bytes | None:
        try:
            return self._commands.get(timeout=timeout)
        except queue.Empty:
            return None

    def _on_loop(self, target: Callable, *args) -> None:
        self.hass.loop.call_soon_threadsafe(target, *args)

    # -- on the event loop --------------------------------------------------

    @callback
    def _know_device(self, device_id: str) -> None:
        if self.device_id is None and device_id:
            self.device_id = device_id
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, CONF_DEVICE_ID: device_id})
            _LOGGER.info("Sense %s is now bound to this entry", device_id)

    @callback
    def _apply_readings(self, report: SensorReport) -> None:
        self._know_device(report.device_id)
        if report.readings:
            self.reading = max(report.readings, key=lambda r: r.at)
            async_dispatcher_send(self.hass, self.signal("reading"))

    @callback
    def _apply_events(self, device_id: str, events: list[DeviceEvent]) -> None:
        self._know_device(device_id)
        for event in events:
            async_dispatcher_send(self.hass, self.signal(event.kind), event.what)

    @callback
    def _apply_sound(self, device_id: str, report: SoundReport) -> None:
        self._know_device(device_id)
        if report.alarm_finished:
            async_dispatcher_send(self.hass, self.signal("alarm"), "finished")
        self.sound = report
        async_dispatcher_send(self.hass, self.signal("sound"))

    @callback
    def _apply_pills(self, report: PillReport) -> None:
        self._know_device(report.device_id)
        pill_tracker(self.hass).async_sightings(report.sightings)
