"""Actions of the GoodWe integration."""

from __future__ import annotations

from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, ATTR_ENTITY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr

from .const import DOMAIN
from .coordinator import GoodweCoordinator

ATTR_PARAMETER = "parameter"
ATTR_VALUE = "value"
SERVICE_GET_PARAMETER = "get_parameter"
SERVICE_SET_PARAMETER = "set_parameter"

GET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_PARAMETER): cv.string,
        vol.Optional(ATTR_ENTITY_ID): cv.entity_id,
    }
)
SET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_PARAMETER): cv.string,
        vol.Required(ATTR_VALUE): vol.Coerce(int),
    }
)


def _coordinator(call: ServiceCall) -> GoodweCoordinator:
    """Return the inverter the action is for."""
    device = dr.async_get(call.hass).async_get(call.data[ATTR_DEVICE_ID])
    for entry in call.hass.config_entries.async_entries(DOMAIN):
        if (
            device
            and entry.entry_id in device.config_entries
            and entry.state is ConfigEntryState.LOADED
        ):
            coordinator: GoodweCoordinator = entry.runtime_data
            return coordinator
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="device_not_found"
    )


async def _get_parameter(call: ServiceCall) -> ServiceResponse:
    """Read a setting, and put it in a helper when one is given."""
    value: Any = await _coordinator(call).async_read_parameter(
        call.data[ATTR_PARAMETER]
    )
    if entity_id := call.data.get(ATTR_ENTITY_ID):
        await call.hass.services.async_call(
            entity_id.split(".")[0],
            "set_value",
            {ATTR_ENTITY_ID: entity_id, ATTR_VALUE: value},
            blocking=True,
            context=call.context,
        )
    if not call.return_response:
        return None
    if value is not None and not isinstance(value, (int, float)):
        value = str(value)
    return {ATTR_PARAMETER: call.data[ATTR_PARAMETER], ATTR_VALUE: value}


async def _set_parameter(call: ServiceCall) -> None:
    """Write a setting."""
    await _coordinator(call).async_write(
        call.data[ATTR_PARAMETER], call.data[ATTR_VALUE]
    )


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PARAMETER,
        _get_parameter,
        schema=GET_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_PARAMETER, _set_parameter, schema=SET_SCHEMA
    )
