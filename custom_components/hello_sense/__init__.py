"""The Hello Sense integration: Home Assistant as the Sense's backend."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_PILL_ID
from .hub import SenseHub
from .pills import pill_tracker

SENSE_PLATFORMS = [Platform.EVENT, Platform.MEDIA_PLAYER, Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH, Platform.TIME]
PILL_PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if CONF_PILL_ID in entry.data:
        pill_tracker(hass).async_add_pill(entry.data[CONF_PILL_ID])
        await hass.config_entries.async_forward_entry_setups(entry, PILL_PLATFORMS)
        return True
    hub = SenseHub(hass, entry)
    await hub.async_start()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, SENSE_PLATFORMS)
    return True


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
