"""The running integration for one Sense: its edge servers and its live state.

The edge calls in from its own threads; everything that touches Home Assistant
is handed to the event loop.
"""

import logging
import queue
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import ALARM, CONF_AES_KEY, CONF_CERTIFICATE, CONF_CLOCK_PORT, CONF_DEVICE_ID, CONF_PRIVATE_KEY, CONF_TLS_PORT, DOMAIN
from .edge.server import EdgeServer
from .protocol.commands import play_sleep_sound, stop_sleep_sound
from .edge.tls import TlsCredentials, tls_edge_server
from .pills import pill_tracker
from .protocol.alarm import Alarm, Ring, next_ring
from .protocol.readings import RoomReading
from .protocol.uploads import DeviceEvent, PillReport, SensorReport, SoundReport
from .settings import COLOURS, Settings

_LOGGER = logging.getLogger(__name__)


def alarm_ids(entry: ConfigEntry) -> list[str]:
    return [subentry_id for subentry_id, subentry in entry.subentries.items() if subentry.subentry_type == ALARM]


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
        self._store: Store[dict] = Store(hass, 1, f"hello_sense.{entry.entry_id}")
        self.settings = Settings()
        self.next_ring: Ring | None = None
        self._ring_timer: Callable[[], None] | None = None
        # Read by the edge's threads; replaced whole, never mutated.
        self._alarm_view: tuple[dict[str, Alarm], int, tuple[int, int]] = ({}, 0, (1, 1))
        self.alarm_ids = alarm_ids(entry)
        self.sense_device_id: str | None = None

    # -- lifecycle ---------------------------------------------------------

    async def async_start(self) -> None:
        # Alarm devices are connected via the Sense's device, so it must exist first.
        self.sense_device_id = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=self.entry.entry_id,
            identifiers={(DOMAIN, self.entry.entry_id)},
            name="Hello Sense",
            manufacturer="Hello",
            model="Sense",
        ).id
        if stored := await self._store.async_load():
            self.settings = Settings.from_dict(stored)
        self.settings = self.settings.for_alarms(self.alarm_ids)
        self._settings_changed()
        await self.hass.async_add_executor_job(self._start_servers)

    async def async_stop(self) -> None:
        if self._ring_timer:
            self._ring_timer()
        await self.hass.async_add_executor_job(self._stop_servers)

    # -- settings, on the event loop ------------------------------------------

    async def async_update_alarm(self, alarm_id: str, **changes) -> None:
        self.settings.alarms[alarm_id] = replace(self.settings.alarms[alarm_id], **changes)
        self.settings.revision += 1
        await self._async_save()

    async def async_update(self, **changes) -> None:
        self.settings = replace(self.settings, **changes)
        await self._async_save()

    async def _async_save(self) -> None:
        await self._store.async_save(self.settings.as_dict())
        self._settings_changed()

    @callback
    def _settings_changed(self) -> None:
        settings = self.settings
        lights_on, lights_off = (COLOURS[name] for name in settings.colours)
        self._alarm_view = ({alarm_id: alarm.as_alarm() for alarm_id, alarm in settings.alarms.items()}, settings.revision, (lights_on, lights_off))
        self.next_ring = next_ring(self._alarm_view[0], dt_util.utcnow(), dt_util.get_default_time_zone())
        if self._ring_timer:
            self._ring_timer()
            self._ring_timer = None
        if self.next_ring:
            self._ring_timer = async_track_point_in_utc_time(self.hass, self._rang, self.next_ring.at)
        async_dispatcher_send(self.hass, self.signal("settings"))

    @callback
    def _rang(self, _now) -> None:
        self._ring_timer = None
        ring = self.next_ring
        if ring and not self.settings.alarms[ring.alarm].weekdays:
            self.hass.async_create_task(self.async_update_alarm(ring.alarm, enabled=False))
        else:
            self._settings_changed()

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

    def alarm_name(self, alarm_id: str) -> str:
        return self.entry.subentries[alarm_id].title

    def signal(self, topic: str) -> str:
        return f"hello_sense_{self.entry.entry_id}_{topic}"

    # -- sleep sounds, on the event loop ---------------------------------------

    @callback
    def play_sleep_sound(self) -> None:
        settings = self.settings
        self._send(play_sleep_sound(settings.sleep_sound, settings.sleep_volume, settings.sleep_minutes, self._command_id()))

    @callback
    def stop_sleep_sound(self) -> None:
        self._send(stop_sleep_sound(self._command_id()))

    def _send(self, command: bytes) -> None:
        # Only the latest command matters: a Sense that was not listening must
        # not replay an evening of play and stop when it comes back.
        while True:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                break
        self._commands.put(command)

    @staticmethod
    def _command_id() -> int:
        return int(dt_util.utcnow().timestamp() * 1000)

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
        alarms, revision, colours = self._alarm_view
        return next_ring(alarms, now, dt_util.get_default_time_zone()), revision, colours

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
