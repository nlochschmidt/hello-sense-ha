"""Sleep Pills: what the Sense relays about each one, shared with each pill's entities."""

from dataclasses import dataclass
from datetime import datetime

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import discovery_flow
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later

from .const import CONF_PILL_ID, DOMAIN, SOURCE_PILL
from .protocol.uploads import PillSighting

# A pill reports at most once a minute, after the minute it moved in; "moving"
# stays on long enough to bridge to the next report.
_MOVING_FOR_SECONDS = 90


@dataclass
class PillState:
    moving: bool = False
    last_movement: datetime | None = None
    battery: int | None = None


def pill_signal(pill_id: str) -> str:
    return f"hello_sense_pill_{pill_id}"


class PillTracker:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.states: dict[str, PillState] = {}
        self._offered: set[str] = set()
        self._stop_moving: dict[str, CALLBACK_TYPE] = {}

    @callback
    def async_add_pill(self, pill_id: str) -> PillState:
        return self.states.setdefault(pill_id, PillState())

    @callback
    def async_remove_pill(self, pill_id: str) -> None:
        self.states.pop(pill_id, None)
        if cancel := self._stop_moving.pop(pill_id, None):
            cancel()

    @callback
    def async_sightings(self, sightings: list[PillSighting]) -> None:
        for sighting in sightings:
            state = self.states.get(sighting.pill_id)
            if state is None:
                self._offer(sighting.pill_id)
                continue
            if sighting.moved:
                state.moving = True
                state.last_movement = max(filter(None, (state.last_movement, sighting.at)))
                self._schedule_stop(sighting.pill_id)
            if sighting.battery is not None:
                state.battery = sighting.battery
            async_dispatcher_send(self.hass, pill_signal(sighting.pill_id))

    @callback
    def _offer(self, pill_id: str) -> None:
        if pill_id in self._offered:
            return
        self._offered.add(pill_id)
        discovery_flow.async_create_flow(self.hass, DOMAIN, context={"source": SOURCE_PILL}, data={CONF_PILL_ID: pill_id})

    @callback
    def _schedule_stop(self, pill_id: str) -> None:
        if cancel := self._stop_moving.pop(pill_id, None):
            cancel()

        @callback
        def still(_now) -> None:
            self._stop_moving.pop(pill_id, None)
            if state := self.states.get(pill_id):
                state.moving = False
                async_dispatcher_send(self.hass, pill_signal(pill_id))

        self._stop_moving[pill_id] = async_call_later(self.hass, _MOVING_FOR_SECONDS, still)


@callback
def pill_tracker(hass: HomeAssistant) -> PillTracker:
    data = hass.data.setdefault(DOMAIN, {})
    if "pills" not in data:
        data["pills"] = PillTracker(hass)
    return data["pills"]
