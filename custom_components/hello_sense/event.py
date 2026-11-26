"""Gestures at the Sense and the moments of an alarm, about five seconds after they happen."""

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SenseEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities(
        [
            SenseEvent(hub, "gesture", "Gesture", ["wave", "hold"]),
            SenseEvent(hub, "alarm", "Alarm", ["ringing", "dismissed", "finished"]),
        ]
    )


class SenseEvent(SenseEntity, EventEntity):
    def __init__(self, hub, kind: str, name: str, event_types: list[str]) -> None:
        super().__init__(hub, f"{kind}_event")
        self._kind = kind
        self._attr_name = name
        self._attr_event_types = event_types

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self.hub.signal(self._kind), self._happened))

    @callback
    def _happened(self, what: str) -> None:
        self._trigger_event(what)
        self.async_write_ha_state()
