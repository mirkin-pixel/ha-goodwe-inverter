"""Buttons of the GoodWe integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import GoodweConfigEntry, GoodweCoordinator
from .entity import GoodweEntity

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class GoodweButtonDescription(ButtonEntityDescription):
    """A setting that is written when pressed."""

    setting: str
    value: Callable[[], Any]


BUTTONS = (
    GoodweButtonDescription(
        key="synchronize_clock",
        entity_category=EntityCategory.CONFIG,
        setting="time",
        # The inverter keeps local time and knows no time zones.
        value=lambda: dt_util.now().replace(tzinfo=None),
    ),
    # Off by default: a stray press on stop costs a day of production.
    GoodweButtonDescription(
        key="start_inverter",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        setting="start",
        value=lambda: 0,
    ),
    GoodweButtonDescription(
        key="stop_inverter",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        setting="stop",
        value=lambda: 0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities(
        GoodweButton(entry.runtime_data, description) for description in BUTTONS
    )


class GoodweButton(GoodweEntity, ButtonEntity):
    """A command to the inverter."""

    entity_description: GoodweButtonDescription

    def __init__(
        self, coordinator: GoodweCoordinator, description: GoodweButtonDescription
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Send the command."""
        description = self.entity_description
        await self.coordinator.async_write(description.setting, description.value())
