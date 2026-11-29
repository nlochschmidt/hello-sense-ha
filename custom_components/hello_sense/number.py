"""How long each alarm rings, and the sleep timer."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AlarmEntity, SettingEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities([SleepTimer(hub, "sleep_timer")])
    for alarm_id in hub.alarm_ids:
        async_add_entities([AlarmRingDuration(hub, alarm_id, "ring_duration", "Ring duration")], config_subentry_id=alarm_id)


class AlarmRingDuration(AlarmEntity, NumberEntity):
    _attr_icon = "mdi:timer-outline"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 60
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    @property
    def native_value(self) -> int:
        return self.alarm.ring_minutes

    async def async_set_native_value(self, value: float) -> None:
        await self.hub.async_update_alarm(self.alarm_id, ring_minutes=int(value))


class SleepTimer(SettingEntity, NumberEntity):
    """How long a sleep sound plays before fading out; 0 plays until stopped."""

    _attr_name = "Sleep timer"
    _attr_icon = "mdi:timer-sand"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_max_value = 600
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    @property
    def native_value(self) -> int:
        return self.hub.settings.sleep_minutes

    async def async_set_native_value(self, value: float) -> None:
        await self.hub.async_update(sleep_minutes=int(value))
