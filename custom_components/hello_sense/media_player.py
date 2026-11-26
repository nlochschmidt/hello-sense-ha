"""Sleep sounds played by the Sense's speaker."""

from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SettingEntity
from .protocol.catalog import SLEEP_SOUNDS

_NAMES_BY_PATH = {path: name for name, path in SLEEP_SOUNDS.items()}


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([SleepSounds(entry.runtime_data, "sleep_sounds")])


class SleepSounds(SettingEntity, MediaPlayerEntity):
    """Plays until stopped or until the sleep timer runs out; a wave at the Sense stops it."""

    _attr_name = "Sleep sounds"
    _attr_source_list = list(SLEEP_SOUNDS)
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.SELECT_SOURCE
        | MediaPlayerEntityFeature.VOLUME_SET
    )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, self.hub.signal("sound"), self._changed))

    @property
    def _playing_name(self) -> str | None:
        sound = self.hub.sound
        if sound is None or not sound.playing:
            return None
        return _NAMES_BY_PATH.get(sound.file_path or "")

    @property
    def state(self) -> MediaPlayerState:
        return MediaPlayerState.PLAYING if self._playing_name else MediaPlayerState.IDLE

    @property
    def source(self) -> str:
        return self._playing_name or self.hub.settings.sleep_sound

    @property
    def volume_level(self) -> float:
        return self.hub.settings.sleep_volume / 100

    async def async_select_source(self, source: str) -> None:
        await self.hub.async_update(sleep_sound=source)
        if self._playing_name:
            self.hub.play_sleep_sound()

    async def async_set_volume_level(self, volume: float) -> None:
        await self.hub.async_update(sleep_volume=round(volume * 100))
        # The Sense only takes a volume when a sound starts, so a change while
        # playing restarts the sound with a short fade.
        if self._playing_name:
            self.hub.play_sleep_sound()

    async def async_media_play(self) -> None:
        self.hub.play_sleep_sound()

    async def async_media_stop(self) -> None:
        self.hub.stop_sleep_sound()

    @callback
    def _changed(self) -> None:
        self.async_write_ha_state()
