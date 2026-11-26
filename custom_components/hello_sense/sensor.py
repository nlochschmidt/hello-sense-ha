"""Room readings from the Sense."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    LIGHT_LUX,
    PERCENTAGE,
    UnitOfSoundPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import SenseEntity
from .protocol.readings import RoomReading


@dataclass(frozen=True, kw_only=True)
class RoomSensorDescription(SensorEntityDescription):
    value: Callable[[RoomReading], float | None]


ROOM_SENSORS = (
    RoomSensorDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value=lambda r: r.temperature,
    ),
    RoomSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value=lambda r: r.humidity,
    ),
    RoomSensorDescription(
        key="illuminance",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=LIGHT_LUX,
        suggested_display_precision=0,
        value=lambda r: r.illuminance,
    ),
    RoomSensorDescription(
        key="particulates",
        name="Particulates",
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        suggested_display_precision=0,
        value=lambda r: r.particulates,
    ),
    RoomSensorDescription(
        key="sound_level",
        name="Sound level",
        device_class=SensorDeviceClass.SOUND_PRESSURE,
        native_unit_of_measurement=UnitOfSoundPressure.DECIBEL,
        suggested_display_precision=0,
        value=lambda r: r.sound,
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    async_add_entities(RoomSensor(hub, description) for description in ROOM_SENSORS)


class RoomSensor(SenseEntity, SensorEntity):
    entity_description: RoomSensorDescription
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hub, description: RoomSensorDescription) -> None:
        super().__init__(hub, description.key)
        self.entity_description = description

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, self.hub.signal("reading"), self._reading_arrived))

    @callback
    def _reading_arrived(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        reading = self.hub.reading
        return None if reading is None else self.entity_description.value(reading)
