"""Switches of the GoodWe integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SETTING_EXPORT_ENABLED
from .coordinator import GoodweConfigEntry, GoodweCoordinator
from .entity import GoodweEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the export limit switch, where the inverter has one."""
    coordinator = entry.runtime_data
    if SETTING_EXPORT_ENABLED in coordinator.data.settings:
        async_add_entities([GoodweExportLimitSwitch(coordinator)])


class GoodweExportLimitSwitch(GoodweEntity, SwitchEntity):
    """Whether the export limit applies."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the switch; its predecessor's ID has no domain in it."""
        key = "grid_export_limit_switch"
        serial = coordinator.inverter.serial_number
        super().__init__(coordinator, key, f"{key}-{serial}")

    @property
    def is_on(self) -> bool:
        """Return whether the limit applies."""
        return self.coordinator.data.settings.get(SETTING_EXPORT_ENABLED) == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Apply the limit."""
        await self.coordinator.async_write(SETTING_EXPORT_ENABLED, 1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Lift the limit."""
        await self.coordinator.async_write(SETTING_EXPORT_ENABLED, 0)
