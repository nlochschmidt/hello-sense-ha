"""Alarm slots on and off, and the weekdays each one repeats on."""

import calendar

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SlotEntity
from .settings import ALARM_SLOTS


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    entities: list[SwitchEntity] = []
    for slot in range(ALARM_SLOTS):
        entities.append(SlotEnabled(hub, slot, "", ""))
        entities.extend(SlotWeekday(hub, slot, day) for day in range(7))
    async_add_entities(entities)


class SlotEnabled(SlotEntity, SwitchEntity):
    _attr_icon = "mdi:alarm"

    @property
    def is_on(self) -> bool:
        return self.slot_settings.enabled

    async def async_turn_on(self, **kwargs) -> None:
        await self.hub.async_update_slot(self.slot, enabled=True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.hub.async_update_slot(self.slot, enabled=False)


class SlotWeekday(SlotEntity, SwitchEntity):
    """Repeat the slot on this weekday. With no weekday on, the slot rings once."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-week"

    def __init__(self, hub, slot: int, day: int) -> None:
        name = calendar.day_name[day]
        super().__init__(hub, slot, name.lower(), name)
        self.day = day

    @property
    def is_on(self) -> bool:
        return self.day in self.slot_settings.weekdays

    async def async_turn_on(self, **kwargs) -> None:
        await self.hub.async_update_slot(self.slot, weekdays=sorted({*self.slot_settings.weekdays, self.day}))

    async def async_turn_off(self, **kwargs) -> None:
        await self.hub.async_update_slot(self.slot, weekdays=[d for d in self.slot_settings.weekdays if d != self.day])
