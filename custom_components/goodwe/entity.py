"""Base entity for the GoodWe integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GoodweCoordinator


class GoodweEntity(CoordinatorEntity[GoodweCoordinator]):
    """An entity of the inverter."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: GoodweCoordinator, key: str, unique_id: str | None = None
    ) -> None:
        """Initialize the entity; the unique ID must stay as it is."""
        super().__init__(coordinator)
        inverter = coordinator.inverter
        serial = inverter.serial_number or ""
        self._attr_translation_key = key
        self._attr_unique_id = unique_id or f"{DOMAIN}-{key}-{serial}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=coordinator.config_entry.title,
            manufacturer="GoodWe",
            model=inverter.model_name,
            serial_number=serial,
            sw_version=" / ".join(
                filter(None, (inverter.firmware, coordinator.arm_version))
            ),
        )
