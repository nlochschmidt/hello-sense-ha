"""The time each alarm rings at."""

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AlarmEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    for alarm_id in hub.alarm_ids:
        async_add_entities([AlarmTime(hub, alarm_id, "time", "Time")], config_subentry_id=alarm_id)


class AlarmTime(AlarmEntity, TimeEntity):
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self) -> time:
        return time.fromisoformat(self.alarm.time)

    async def async_set_value(self, value: time) -> None:
        await self.hub.async_update_alarm(self.alarm_id, time=value.replace(second=0, microsecond=0).isoformat())
