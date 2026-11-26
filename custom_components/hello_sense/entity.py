"""Shared base for the Sense's entities."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .hub import SenseHub


class SenseEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: SenseHub, key: str) -> None:
        self.hub = hub
        self._attr_unique_id = f"{hub.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub.entry.entry_id)},
            name="Hello Sense",
            manufacturer="Hello",
            model="Sense",
        )


class SettingEntity(SenseEntity):
    """An entity showing (and usually changing) something the user configures."""

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self.hub.signal("settings"), self._changed))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()


class SlotEntity(SettingEntity):
    """Part of one of the alarm slots, numbered from 1 for people."""

    def __init__(self, hub: SenseHub, slot: int, key: str, name: str) -> None:
        super().__init__(hub, f"alarm_{slot + 1}_{key}" if key else f"alarm_{slot + 1}")
        self.slot = slot
        self._attr_name = f"Alarm {slot + 1} {name}".strip()

    @property
    def slot_settings(self):
        return self.hub.settings.slots[self.slot]
