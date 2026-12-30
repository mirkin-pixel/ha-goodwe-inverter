"""The GoodWe integration."""

from __future__ import annotations

from goodwe import InverterError, connect
from goodwe.const import GOODWE_TCP_PORT, GOODWE_UDP_PORT

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_PROTOCOL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .connection import UnsupportedInverterError, async_read_arm_version, check_family
from .const import (
    CONF_KEEP_ALIVE,
    CONF_MODBUS_ID,
    CONF_MODEL_FAMILY,
    CONF_NETWORK_RETRIES,
    CONF_NETWORK_TIMEOUT,
    DEFAULT_KEEP_ALIVE,
    DEFAULT_MODBUS_ID,
    DEFAULT_NETWORK_RETRIES,
    DEFAULT_NETWORK_TIMEOUT,
    DOMAIN,
    SUPPORTED_FAMILY,
)
from .coordinator import GoodweConfigEntry, GoodweCoordinator
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GoodweConfigEntry) -> bool:
    """Set up an inverter."""
    # The custom integration this replaces keeps the address in the options.
    settings = {**entry.data, **entry.options}
    port = settings.get(CONF_PORT) or (
        GOODWE_TCP_PORT if settings.get(CONF_PROTOCOL) == "TCP" else GOODWE_UDP_PORT
    )
    # Any other value, "none" included, lets the library find out.
    family = settings.get(CONF_MODEL_FAMILY)
    try:
        inverter = await connect(
            settings[CONF_HOST],
            port,
            family=SUPPORTED_FAMILY if family == SUPPORTED_FAMILY else None,
            comm_addr=settings.get(CONF_MODBUS_ID) or DEFAULT_MODBUS_ID,
            timeout=settings.get(CONF_NETWORK_TIMEOUT) or DEFAULT_NETWORK_TIMEOUT,
            retries=settings.get(CONF_NETWORK_RETRIES, DEFAULT_NETWORK_RETRIES),
        )
        check_family(inverter)
    except UnsupportedInverterError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key="unsupported",
            translation_placeholders={"model": str(err)},
        ) from err
    except (InverterError, OSError) as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="no_answer"
        ) from err
    inverter.set_keep_alive(settings.get(CONF_KEEP_ALIVE) or DEFAULT_KEEP_ALIVE)

    coordinator = GoodweCoordinator(hass, entry, inverter)
    coordinator.arm_version = await async_read_arm_version(inverter)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GoodweConfigEntry) -> bool:
    """Unload an inverter."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # With keep-alive on, the connection would otherwise stay open.
        await entry.runtime_data.inverter._protocol.close()
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: GoodweConfigEntry) -> bool:
    """Bring an entry of an older version of either predecessor up to date."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        # Setup works out a port that is missing, so nothing has to be added.
        data = {key: value for key, value in entry.data.items() if value is not None}
        hass.config_entries.async_update_entry(entry, data=data, version=2)
    return True
