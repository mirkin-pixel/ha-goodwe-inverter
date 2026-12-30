"""Sensors of the GoodWe integration."""

from __future__ import annotations

from typing import Any

from goodwe import Sensor, SensorKind
from goodwe.sensor import Enum2

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import (
    METER_COMM_STATUS,
    STATUS_SLEEPING,
    STATUSES,
    GoodweConfigEntry,
    GoodweCoordinator,
)
from .entity import GoodweEntity
from .own_use import own_use_sensors

PARALLEL_UPDATES = 0

MAIN_SENSORS = {
    "ppv",
    "total_inverter_power",
    "e_day",
    "e_total",
    "house_consumption",
    "meter_active_power",
    "meter_e_total_exp",
    "meter_e_total_imp",
}
# On from the start; every other reading can be switched on by hand.
ENABLED_SENSORS = MAIN_SENSORS | {
    "ppv1",
    "ppv2",
    "ppv3",
    "ppv4",
    "vpv1",
    "vpv2",
    "vpv3",
    "vpv4",
    "vgrid1",
    "vgrid2",
    "vgrid3",
    "temperature",
}
# Meaningless without a GoodWe meter.
METER_SENSORS = {
    "meter_active_power",
    "meter_e_total_exp",
    "meter_e_total_imp",
    "meter_comm_status",
    "meter_comm_label",
    "house_consumption",
}
# Counters stay readable while the inverter does not answer.
COUNTERS = {"e_day", "e_total"}

# By the unit the library gives.
BY_UNIT: dict[str, tuple[SensorDeviceClass, SensorStateClass]] = {
    "A": (SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT),
    "mA": (SensorDeviceClass.CURRENT, SensorStateClass.MEASUREMENT),
    "V": (SensorDeviceClass.VOLTAGE, SensorStateClass.MEASUREMENT),
    "W": (SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT),
    "kWh": (SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING),
    "VA": (SensorDeviceClass.APPARENT_POWER, SensorStateClass.MEASUREMENT),
    "var": (SensorDeviceClass.REACTIVE_POWER, SensorStateClass.MEASUREMENT),
    "C": (SensorDeviceClass.TEMPERATURE, SensorStateClass.MEASUREMENT),
    "Hz": (SensorDeviceClass.FREQUENCY, SensorStateClass.MEASUREMENT),
    "h": (SensorDeviceClass.DURATION, SensorStateClass.MEASUREMENT),
}
UNITS = {"C": "°C"}
TEXT_SENSORS = {"timestamp", "derating_mode_label"}
ICONS = {
    SensorKind.PV: "mdi:solar-power",
    SensorKind.AC: "mdi:power-plug-outline",
    SensorKind.GRID: "mdi:transmission-tower",
}


def describe(sensor: Sensor, values: dict[str, Any]) -> SensorEntityDescription:
    """Describe a reading of the library to Home Assistant."""
    key = sensor.id_
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    unit: str | None = None
    options: list[str] | None = None
    if isinstance(sensor, Enum2):
        device_class = SensorDeviceClass.ENUM
        options = list(dict.fromkeys(sensor._labels.values()))
    elif sensor.unit in BY_UNIT:
        device_class, state_class = BY_UNIT[sensor.unit]
        unit = UNITS.get(sensor.unit, sensor.unit)
    elif key not in TEXT_SENSORS:
        state_class = SensorStateClass.MEASUREMENT
        unit = sensor.unit
    # A string with no voltage at all while the inverter runs has no panels.
    unused_string = key[:-1] in ("ppv", "vpv") and not values.get(f"vpv{key[-1]}")
    return SensorEntityDescription(
        key=key,
        device_class=device_class,
        state_class=state_class,
        native_unit_of_measurement=unit,
        options=options,
        icon=ICONS.get(sensor.kind) if device_class is None else None,
        entity_category=None if key in MAIN_SENSORS else EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=key in ENABLED_SENSORS and not unused_string,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    values = coordinator.data.values
    has_meter = bool(values.get(METER_COMM_STATUS))
    entities: list[SensorEntity] = [
        GoodweStatusSensor(coordinator),
        GoodweHighestVoltageSensor(coordinator),
        *own_use_sensors(coordinator),
    ]
    entities.extend(
        GoodweSensor(coordinator, describe(sensor, values))
        for sensor in coordinator.inverter.sensors()
        if sensor.id_ in values and (has_meter or sensor.id_ not in METER_SENSORS)
    )
    async_add_entities(entities)


class GoodweSensor(GoodweEntity, SensorEntity):
    """A reading of the inverter."""

    def __init__(
        self, coordinator: GoodweCoordinator, description: SensorEntityDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Return whether there is something to show."""
        key = self.entity_description.key
        return key in self.coordinator.data.values and (
            super().available or key in COUNTERS
        )

    @property
    def native_value(self) -> Any:
        """Return the reading."""
        key = self.entity_description.key
        value = self.coordinator.data.values.get(key)
        if value is not None and key in TEXT_SENSORS:
            return str(value)
        if self.options is not None and value not in self.options:
            return None
        return value


class GoodweStatusSensor(GoodweEntity, SensorEntity):
    """What the inverter is doing, sleeping included."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [*STATUSES.values(), STATUS_SLEEPING]

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "status")

    @property
    def native_value(self) -> str | None:
        """Return the status."""
        return self.coordinator.data.status


class GoodweHighestVoltageSensor(GoodweEntity, SensorEntity):
    """The voltage of the phase that is highest."""

    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "V"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "grid_voltage_highest")

    @property
    def available(self) -> bool:
        """Return False while there is no voltage."""
        return super().available and bool(self.coordinator.data.voltages)

    @property
    def native_value(self) -> float | None:
        """Return the highest voltage."""
        return max(self.coordinator.data.voltages.values(), default=None)
