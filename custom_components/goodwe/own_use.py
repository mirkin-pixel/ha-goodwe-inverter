"""Own use of solar power, from the sensors of a smart meter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, PERCENTAGE, UnitOfPower
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.unit_conversion import PowerConverter

from .const import CONF_GRID_EXPORT, CONF_GRID_IMPORT
from .coordinator import GoodweCoordinator
from .entity import GoodweEntity


@dataclass(frozen=True, kw_only=True)
class OwnUseDescription(SensorEntityDescription):
    """A value worked out from production and net import, in watts."""

    value: Callable[[float, float], float | None]


def _own_use(solar: float, net: float) -> float:
    """Return the solar power that stays in the house."""
    return min(solar, max(0, solar + net))


SENSORS = (
    OwnUseDescription(
        key="home_consumption",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value=lambda solar, net: max(0, solar + net),
    ),
    OwnUseDescription(
        key="own_use",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value=_own_use,
    ),
    OwnUseDescription(
        key="own_use_share",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value=lambda solar, net: _own_use(solar, net) / solar * 100 if solar else None,
    ),
)


def _watts(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return the power of a sensor in watts."""
    if (state := hass.states.get(entity_id)) is None:
        return None
    try:
        unit = state.attributes[ATTR_UNIT_OF_MEASUREMENT]
        return PowerConverter.convert(float(state.state), unit, UnitOfPower.WATT)
    except KeyError, ValueError:
        return None


def own_use_sensors(coordinator: GoodweCoordinator) -> list[OwnUseSensor]:
    """Return the sensors, once a grid sensor has been chosen."""
    if not coordinator.config_entry.options.get(CONF_GRID_IMPORT):
        return []
    return [OwnUseSensor(coordinator, description) for description in SENSORS]


class OwnUseSensor(GoodweEntity, SensorEntity):
    """A value that follows both the inverter and the smart meter."""

    entity_description: OwnUseDescription

    def __init__(
        self, coordinator: GoodweCoordinator, description: OwnUseDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        options = coordinator.config_entry.options
        self._import: str = options[CONF_GRID_IMPORT]
        self._export: str | None = options.get(CONF_GRID_EXPORT)

    async def async_added_to_hass(self) -> None:
        """Follow the smart meter as well."""
        await super().async_added_to_hass()
        sources = [source for source in (self._import, self._export) if source]
        self.async_on_remove(
            async_track_state_change_event(self.hass, sources, self._meter_changed)
        )

    @callback
    def _meter_changed(self, event: Event[EventStateChangedData]) -> None:
        """Work the value out again."""
        self.async_write_ha_state()

    def _net(self) -> float | None:
        """Return what comes from the grid, negative when returning."""
        taken = _watts(self.hass, self._import)
        returned = _watts(self.hass, self._export) if self._export else 0
        return None if taken is None or returned is None else taken - returned

    @property
    def available(self) -> bool:
        """Return whether both sides are known."""
        solar = self.coordinator.data.values.get("total_inverter_power")
        return super().available and solar is not None and self._net() is not None

    @property
    def native_value(self) -> float | None:
        """Return the value."""
        if (net := self._net()) is None:
            return None
        solar = self.coordinator.data.values["total_inverter_power"]
        return self.entity_description.value(solar, net)
