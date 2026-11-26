"""Whether a Sleep Pill moved in the last minute."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_PILL_ID
from .pill_entity import PillEntity
from .pills import pill_tracker


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    pill_id = entry.data[CONF_PILL_ID]
    async_add_entities([PillMoving(pill_id, pill_tracker(hass).async_add_pill(pill_id), "moving")])


class PillMoving(PillEntity, BinarySensorEntity):
    _attr_name = "Moving"
    _attr_device_class = BinarySensorDeviceClass.MOTION

    @property
    def is_on(self) -> bool:
        return self.pill.moving
