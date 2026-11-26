"""The time each alarm slot rings at."""

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SlotEntity
from .settings import ALARM_SLOTS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(SlotTime(entry.runtime_data, slot, "time", "time") for slot in range(ALARM_SLOTS))


class SlotTime(SlotEntity, TimeEntity):
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self) -> time:
        return time.fromisoformat(self.slot_settings.time)

    async def async_set_value(self, value: time) -> None:
        await self.hub.async_update_slot(self.slot, time=value.replace(second=0, microsecond=0).isoformat())
