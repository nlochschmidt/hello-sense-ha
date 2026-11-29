"""The Hello Sense integration: Home Assistant as the Sense's backend."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CONF_PILL_ID
from .hub import SenseHub, alarm_ids
from .pills import pill_tracker

SENSE_PLATFORMS = [Platform.EVENT, Platform.MEDIA_PLAYER, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.TIME]
PILL_PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.version == 1:
        # Version 1 had two fixed alarm slots on the Sense's device; alarms are
        # subentries now, each with its own device.
        registry = er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.unique_id.startswith(f"{entry.entry_id}_alarm_"):
                registry.async_remove(entity.entity_id)
        hass.config_entries.async_update_entry(entry, version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if CONF_PILL_ID in entry.data:
        pill_tracker(hass).async_add_pill(entry.data[CONF_PILL_ID])
        await hass.config_entries.async_forward_entry_setups(entry, PILL_PLATFORMS)
        return True
    hub = SenseHub(hass, entry)
    await hub.async_start()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, SENSE_PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload_when_alarms_change))
    return True


async def _reload_when_alarms_change(hass: HomeAssistant, entry: ConfigEntry) -> None:
    # The entry also changes when it learns the Sense's id; only a new or
    # deleted alarm needs its entities set up or taken down.
    if alarm_ids(entry) != entry.runtime_data.alarm_ids:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if CONF_PILL_ID in entry.data:
        unloaded = await hass.config_entries.async_unload_platforms(entry, PILL_PLATFORMS)
        if unloaded:
            pill_tracker(hass).async_remove_pill(entry.data[CONF_PILL_ID])
        return unloaded
    unloaded = await hass.config_entries.async_unload_platforms(entry, SENSE_PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
