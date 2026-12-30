"""Diagnostics of the GoodWe integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import GoodweConfigEntry

# Diagnostics end up in public issues; the serial number opens the SEMS portal.
TO_REDACT = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GoodweConfigEntry
) -> dict[str, Any]:
    """Return what is needed to look into a problem."""
    coordinator = entry.runtime_data
    inverter = coordinator.inverter
    data = coordinator.data
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "entry_options": async_redact_data(dict(entry.options), TO_REDACT),
        "inverter": {
            "family": type(inverter).__name__,
            "model": inverter.model_name,
            "firmware": inverter.firmware,
            "arm_version": coordinator.arm_version,
        },
        "last_update_success": coordinator.last_update_success,
        "status": data.status,
        "errors": data.errors,
        "derating": data.derating,
        "read_at": data.read_at.isoformat(),
        "values": {
            key: value if isinstance(value, (int, float, type(None))) else str(value)
            for key, value in data.values.items()
        },
        "settings": data.settings,
    }
