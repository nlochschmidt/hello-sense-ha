"""The Hello Sense integration: Home Assistant as the Sense's backend."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_PILL_ID
from .hub import SenseHub

SENSE_PLATFORMS = [Platform.EVENT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if CONF_PILL_ID in entry.data:
        return True
    hub = SenseHub(hass, entry)
    await hub.async_start()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, SENSE_PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if CONF_PILL_ID in entry.data:
        return True
    unloaded = await hass.config_entries.async_unload_platforms(entry, SENSE_PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
