"""Binary sensors of the GoodWe integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import GoodweConfigEntry, GoodweCoordinator, GoodweData
from .entity import GoodweEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GoodweProblemDescription(BinarySensorEntityDescription):
    """A condition with its reasons."""

    is_on: Callable[[GoodweData], bool]
    reasons: Callable[[GoodweData], list[str]]


PROBLEMS = (
    GoodweProblemDescription(
        key="fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on=lambda data: data.status == "fault" or bool(data.errors),
        reasons=lambda data: data.errors,
    ),
    GoodweProblemDescription(
        key="derating",
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on=lambda data: bool(data.derating),
        reasons=lambda data: data.derating,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            GoodweConnection(coordinator),
            *(GoodweProblem(coordinator, description) for description in PROBLEMS),
        ]
    )


class GoodweConnection(GoodweEntity, BinarySensorEntity):
    """Whether the inverter answers."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, "connection")

    @property
    def available(self) -> bool:
        """Return True: not answering is an answer here."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether the last poll was answered."""
        coordinator = self.coordinator
        return coordinator.last_update_success and not coordinator.data.asleep


class GoodweProblem(GoodweEntity, BinarySensorEntity):
    """A condition the inverter reports, with the reasons as attribute."""

    entity_description: GoodweProblemDescription

    def __init__(
        self, coordinator: GoodweCoordinator, description: GoodweProblemDescription
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        """Return False while asleep: the inverter does not say."""
        return super().available and not self.coordinator.data.asleep

    @property
    def is_on(self) -> bool:
        """Return whether the condition holds."""
        return self.entity_description.is_on(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return why."""
        return {"reasons": self.entity_description.reasons(self.coordinator.data)}
