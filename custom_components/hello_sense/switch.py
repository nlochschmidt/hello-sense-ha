"""Each alarm on and off, and the weekdays it repeats on."""

import calendar

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AlarmEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    for alarm_id in hub.alarm_ids:
        async_add_entities(
            [AlarmEnabled(hub, alarm_id), *(AlarmWeekday(hub, alarm_id, day) for day in range(7))],
            config_subentry_id=alarm_id,
        )


class AlarmEnabled(AlarmEntity, SwitchEntity):
    _attr_icon = "mdi:alarm"

    @property
    def is_on(self) -> bool:
        return self.alarm.enabled

    async def async_turn_on(self, **kwargs) -> None:
        await self.hub.async_update_alarm(self.alarm_id, enabled=True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.hub.async_update_alarm(self.alarm_id, enabled=False)


class AlarmWeekday(AlarmEntity, SwitchEntity):
    """Repeat the alarm on this weekday. With no weekday on, the alarm rings once."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:calendar-week"

    def __init__(self, hub, alarm_id: str, day: int) -> None:
        name = calendar.day_name[day]
        super().__init__(hub, alarm_id, name.lower(), name)
        self.day = day

    @property
    def is_on(self) -> bool:
        return self.day in self.alarm.weekdays

    async def async_turn_on(self, **kwargs) -> None:
        await self.hub.async_update_alarm(self.alarm_id, weekdays=sorted({*self.alarm.weekdays, self.day}))

    async def async_turn_off(self, **kwargs) -> None:
        await self.hub.async_update_alarm(self.alarm_id, weekdays=[d for d in self.alarm.weekdays if d != self.day])
