"""Alarm sounds per slot, and the ring colours the Sense shows on a wave."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SettingEntity, SlotEntity
from .protocol.catalog import ALARM_SOUNDS
from .settings import ALARM_SLOTS, COLOURS

_SOUND_IDS = {name: sound for sound, name in ALARM_SOUNDS.items()}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities(
        [
            *(SlotSound(hub, slot, "sound", "sound") for slot in range(ALARM_SLOTS)),
            RingColourSelect(hub, 0, "lights on"),
            RingColourSelect(hub, 1, "lights off"),
        ]
    )


class SlotSound(SlotEntity, SelectEntity):
    _attr_icon = "mdi:music-note"
    _attr_options = list(_SOUND_IDS)

    @property
    def current_option(self) -> str:
        return ALARM_SOUNDS[self.slot_settings.sound]

    async def async_select_option(self, option: str) -> None:
        await self.hub.async_update_slot(self.slot, sound=_SOUND_IDS[option])


class RingColourSelect(SettingEntity, SelectEntity):
    """Shown briefly when someone waves at the Sense, or the room lights go out."""

    _attr_icon = "mdi:circle-slice-8"
    _attr_options = list(COLOURS)

    def __init__(self, hub, which: int, lights: str) -> None:
        super().__init__(hub, f"ring_colour_{lights.replace(' ', '_')}")
        self.which = which
        self._attr_name = f"Ring colour {lights}"

    @property
    def current_option(self) -> str:
        return self.hub.settings.colours[self.which]

    async def async_select_option(self, option: str) -> None:
        colours = list(self.hub.settings.colours)
        colours[self.which] = option
        await self.hub.async_update(colours=colours)
