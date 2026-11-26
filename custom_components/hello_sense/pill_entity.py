"""Shared base for a Sleep Pill's entities."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .config_flow import pill_name
from .const import DOMAIN
from .pills import PillState, pill_signal


class PillEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, pill_id: str, state: PillState, key: str) -> None:
        self.pill_id = pill_id
        self.pill = state
        self._attr_unique_id = f"{pill_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, pill_id)},
            name=pill_name(pill_id),
            manufacturer="Hello",
            model="Sleep Pill",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, pill_signal(self.pill_id), self._changed))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()
