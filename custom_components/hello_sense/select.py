"""Each alarm's sound and repeat, and the ring colours the Sense shows on a wave."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AlarmEntity, SettingEntity
from .protocol.catalog import ALARM_SOUNDS
from .settings import COLOURS, CUSTOM_REPEAT, REPEATS, repeat_of

_SOUND_IDS = {name: sound for sound, name in ALARM_SOUNDS.items()}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities(
        [
            RingColourSelect(hub, 0, "lights_on", "Color on gesture in bright conditions"),
            RingColourSelect(hub, 1, "lights_off", "Color on gesture in dark conditions"),
        ]
    )
    for alarm_id in hub.alarm_ids:
        async_add_entities(
            [AlarmSound(hub, alarm_id, "sound", "Sound"), AlarmRepeat(hub, alarm_id, "repeat", "Repeat")],
            config_subentry_id=alarm_id,
        )


class AlarmSound(AlarmEntity, SelectEntity):
    _attr_icon = "mdi:music-note"
    _attr_options = list(_SOUND_IDS)

    @property
    def current_option(self) -> str:
        return ALARM_SOUNDS[self.alarm.sound]

    async def async_select_option(self, option: str) -> None:
        await self.hub.async_update_alarm(self.alarm_id, sound=_SOUND_IDS[option])


class AlarmRepeat(AlarmEntity, SelectEntity):
    """The weekdays as one of the usual patterns. Custom days are toggled one by one."""

    _attr_icon = "mdi:calendar-sync"
    _attr_options = [*REPEATS, CUSTOM_REPEAT]

    @property
    def current_option(self) -> str:
        return repeat_of(self.alarm.weekdays)

    async def async_select_option(self, option: str) -> None:
        if option != CUSTOM_REPEAT:
            await self.hub.async_update_alarm(self.alarm_id, weekdays=sorted(REPEATS[option]))


class RingColourSelect(SettingEntity, SelectEntity):
    """Shown briefly on a wave. The Sense keeps one colour for a lit room
    and one for a dark room, and picks by its light sensor."""

    _attr_icon = "mdi:circle-slice-8"
    _attr_options = list(COLOURS)

    def __init__(self, hub, which: int, lights: str, name: str) -> None:
        super().__init__(hub, f"ring_colour_{lights}")
        self.which = which
        self._attr_name = name

    @property
    def current_option(self) -> str:
        return self.hub.settings.colours[self.which]

    async def async_select_option(self, option: str) -> None:
        colours = list(self.hub.settings.colours)
        colours[self.which] = option
        await self.hub.async_update(colours=colours)
