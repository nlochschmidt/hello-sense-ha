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

from .const import CONF_PILL_ID
from .entity import SenseEntity, SettingEntity
from .pill_entity import PillEntity
from .pills import pill_tracker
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
    if CONF_PILL_ID in entry.data:
        pill_id = entry.data[CONF_PILL_ID]
        state = pill_tracker(hass).async_add_pill(pill_id)
        async_add_entities([PillBattery(pill_id, state, "battery"), PillLastMovement(pill_id, state, "last_movement")])
        return
    hub = entry.runtime_data
    async_add_entities([*(RoomSensor(hub, description) for description in ROOM_SENSORS), NextAlarm(hub, "next_alarm")])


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


class PillBattery(PillEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return self.pill.battery


class PillLastMovement(PillEntity, SensorEntity):
    _attr_name = "Last movement"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self):
        return self.pill.last_movement


class NextAlarm(SettingEntity, SensorEntity):
    _attr_name = "Next alarm"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self):
        ring = self.hub.next_ring
        return None if ring is None else ring.at

    @property
    def extra_state_attributes(self):
        ring = self.hub.next_ring
        return {} if ring is None else {"alarm": self.hub.alarm_name(ring.alarm)}
