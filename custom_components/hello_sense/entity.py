"""Shared base for the Sense's entities and its alarms' entities."""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .hub import SenseHub
from .settings import AlarmSettings


class HubEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: SenseHub) -> None:
        self.hub = hub


class SenseEntity(HubEntity):
    def __init__(self, hub: SenseHub, key: str) -> None:
        super().__init__(hub)
        self._attr_unique_id = f"{hub.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, hub.entry.entry_id)})


class FollowsSettings(HubEntity):
    """An entity showing (and usually changing) something the user configures."""

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self.hub.signal("settings"), self._changed))

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()


class SettingEntity(SenseEntity, FollowsSettings):
    pass


class AlarmEntity(FollowsSettings):
    """Part of one alarm, on the alarm's own device. Without a key it is the alarm's on/off."""

    def __init__(self, hub: SenseHub, alarm_id: str, key: str | None = None, name: str | None = None) -> None:
        super().__init__(hub)
        self.alarm_id = alarm_id
        self._attr_unique_id = f"{alarm_id}_{key}" if key else alarm_id
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, alarm_id)},
            name=hub.alarm_name(alarm_id),
            manufacturer="Hello",
            model="Alarm",
            via_device_id=hub.sense_device_id,
        )

    @property
    def alarm(self) -> AlarmSettings:
        return self.hub.settings.alarms[self.alarm_id]
