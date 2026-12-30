"""Config flow for the GoodWe integration."""

from __future__ import annotations

import logging
from typing import Any

from goodwe import Inverter, InverterError
import probatio as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_SCAN_INTERVAL,
    UnitOfElectricPotential,
    UnitOfTime,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .connection import UnsupportedInverterError, async_detect
from .const import (
    CONF_GRID_EXPORT,
    CONF_GRID_IMPORT,
    CONF_KEEP_ALIVE,
    CONF_MODBUS_ID,
    CONF_MODEL_FAMILY,
    CONF_NETWORK_RETRIES,
    CONF_NETWORK_TIMEOUT,
    CONF_VOLTAGE_WARNING,
    DEFAULT_KEEP_ALIVE,
    DEFAULT_MODBUS_ID,
    DEFAULT_NAME,
    DEFAULT_NETWORK_RETRIES,
    DEFAULT_NETWORK_TIMEOUT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_VOLTAGE_WARNING,
    DOMAIN,
    SUPPORTED_FAMILY,
)
from .coordinator import GoodweConfigEntry

_LOGGER = logging.getLogger(__name__)

HOST_SCHEMA = vol.Schema({vol.Required(CONF_HOST): str})
CONNECTION_KEYS = (CONF_HOST, CONF_PORT, CONF_PROTOCOL, CONF_MODEL_FAMILY)


def _whole(low: int, high: int, unit: str | None = None) -> vol.All:
    """Ask for a whole number."""
    config = NumberSelectorConfig(
        min=low, max=high, step=1, mode=NumberSelectorMode.BOX
    )
    if unit:
        config["unit_of_measurement"] = unit
    return vol.All(NumberSelector(config), vol.Coerce(int))


POWER_SENSOR = EntitySelector(
    EntitySelectorConfig(domain="sensor", device_class="power")
)
GRID_SENSORS = (CONF_GRID_IMPORT, CONF_GRID_EXPORT)

OPTIONS: dict[str, tuple[Any, Any]] = {
    CONF_SCAN_INTERVAL: (DEFAULT_SCAN_INTERVAL, _whole(5, 600, UnitOfTime.SECONDS)),
    CONF_VOLTAGE_WARNING: (
        DEFAULT_VOLTAGE_WARNING,
        _whole(230, 260, UnitOfElectricPotential.VOLT),
    ),
    CONF_NETWORK_TIMEOUT: (DEFAULT_NETWORK_TIMEOUT, _whole(1, 30, UnitOfTime.SECONDS)),
    CONF_NETWORK_RETRIES: (DEFAULT_NETWORK_RETRIES, _whole(0, 20)),
    CONF_MODBUS_ID: (DEFAULT_MODBUS_ID, _whole(0, 247)),
    CONF_KEEP_ALIVE: (DEFAULT_KEEP_ALIVE, BooleanSelector()),
}


class GoodweConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up an inverter by its address."""

    # The version of both predecessors, so an entry can go back to them.
    VERSION = 2

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: GoodweConfigEntry) -> GoodweOptionsFlow:
        """Return the options flow."""
        return GoodweOptionsFlow()

    async def _async_find(
        self, host: str, errors: dict[str, str]
    ) -> tuple[Inverter, dict[str, Any]] | None:
        """Find the inverter, or say in errors why not."""
        try:
            inverter, port = await async_detect(host)
        except UnsupportedInverterError:
            errors["base"] = "unsupported"
        except InverterError:
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while looking for the inverter")
            errors["base"] = "unknown"
        else:
            await self.async_set_unique_id(inverter.serial_number)
            return inverter, {
                CONF_HOST: host,
                CONF_PORT: port,
                CONF_MODEL_FAMILY: SUPPORTED_FAMILY,
            }
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address of the inverter."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if found := await self._async_find(host, errors):
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=DEFAULT_NAME, data=found[1])
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(HOST_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new address of the same inverter."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if found := await self._async_find(host, errors):
                self._abort_if_unique_id_mismatch(reason="another_inverter")
                # An address left in the options would win from the new one.
                options = {
                    key: value
                    for key, value in entry.options.items()
                    if key not in CONNECTION_KEYS
                }
                return self.async_update_reload_and_abort(
                    entry, data=found[1], options=options
                )
        current = {CONF_HOST: entry.options.get(CONF_HOST, entry.data[CONF_HOST])}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                HOST_SCHEMA, user_input or current
            ),
            errors=errors,
        )


class GoodweOptionsFlow(OptionsFlowWithReload):
    """How often and how patiently to poll."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the options."""
        stored = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            if CONF_GRID_EXPORT in user_input and CONF_GRID_IMPORT not in user_input:
                errors[CONF_GRID_IMPORT] = "import_missing"
            else:
                # An emptied field is absent from the input.
                kept = {k: v for k, v in stored.items() if k not in GRID_SENSORS}
                return self.async_create_entry(data={**kept, **user_input})
        schema: dict[Any, Any] = {
            vol.Optional(key): POWER_SENSOR for key in GRID_SENSORS
        }
        for key, (default, selector) in OPTIONS.items():
            value = stored.get(key)
            value = default if value is None else value
            schema[vol.Required(key, default=value)] = selector
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input or stored
            ),
            errors=errors,
        )
