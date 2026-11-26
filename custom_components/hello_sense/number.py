"""How long each alarm slot rings."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SlotEntity
from .settings import ALARM_SLOTS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(SlotRingDuration(entry.runtime_data, slot, "ring_duration", "ring duration") for slot in range(ALARM_SLOTS))


class SlotRingDuration(SlotEntity, NumberEntity):
    _attr_icon = "mdi:timer-outline"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 60
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    @property
    def native_value(self) -> int:
        return self.slot_settings.ring_minutes

    async def async_set_native_value(self, value: float) -> None:
        await self.hub.async_update_slot(self.slot, ring_minutes=int(value))
