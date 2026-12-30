"""Numbers of the GoodWe integration."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SETTING_EXPORT_LIMIT
from .coordinator import GoodweConfigEntry, GoodweCoordinator
from .entity import GoodweEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the export limit, where the inverter has one."""
    coordinator = entry.runtime_data
    if SETTING_EXPORT_LIMIT in coordinator.data.settings:
        async_add_entities([GoodweExportLimit(coordinator)])


class GoodweExportLimit(GoodweEntity, NumberEntity):
    """How much may go to the grid while the limit is switched on."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the number, in the unit this model uses."""
        super().__init__(coordinator, SETTING_EXPORT_LIMIT)
        units = {s.id_: s.unit for s in coordinator.inverter.settings()}
        if units.get(SETTING_EXPORT_LIMIT) == "%":
            self._attr_native_unit_of_measurement = PERCENTAGE
            self._attr_native_max_value = 200
            self._attr_native_step = 1
        else:
            self._attr_device_class = NumberDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
            self._attr_native_max_value = 10000
            self._attr_native_step = 100

    @property
    def native_value(self) -> float | None:
        """Return the limit."""
        return self.coordinator.data.settings.get(SETTING_EXPORT_LIMIT)

    async def async_set_native_value(self, value: float) -> None:
        """Set the limit."""
        await self.coordinator.async_write(SETTING_EXPORT_LIMIT, int(value))
