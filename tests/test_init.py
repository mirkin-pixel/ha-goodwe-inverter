"""Tests for setup, and for taking over from the predecessor."""

from goodwe import InverterError
from goodwe.et import ET
import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er

from .conftest import HOST, SERIAL


async def test_unload(hass, loaded):
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert loaded.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("error", [InverterError("x"), OSError()])
async def test_no_answer_is_retried(hass, entry, connect, error):
    connect.side_effect = error
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_first_poll_fails(hass, entry, connect, inverter):
    inverter.read_runtime_data.side_effect = InverterError("x")
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_other_family(hass, entry, connect):
    connect.return_value = ET(HOST, 8899)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR


async def test_predecessor_options(hass, entry, connect):
    """An entry of mletenay's integration works as it is."""
    hass.config_entries.async_update_entry(
        entry,
        data={"host": "192.0.2.1", "protocol": "UDP", "model_family": "none"},
        options={
            "host": HOST,
            "protocol": "TCP",
            "keep_alive": True,
            "model_family": "none",
            "scan_interval": 5,
            "modbus_id": 0,
            "network_retries": 10,
            "network_timeout": 1,
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert connect.call_args.args == (HOST, 502)
    assert connect.call_args.kwargs == {
        "family": None,
        "comm_addr": 0,
        "timeout": 1,
        "retries": 10,
    }


async def test_predecessor_ids(hass, entry, connect):
    """The entities keep their name, and with it their history."""
    registry = er.async_get(hass)
    old = {
        ("sensor", f"goodwe-e_total-{SERIAL}"): "sensor.mine_total",
        ("sensor", f"goodwe-ppv-{SERIAL}"): "sensor.mine_power",
        ("switch", f"grid_export_limit_switch-{SERIAL}"): "switch.mine",
        ("number", f"goodwe-grid_export_limit-{SERIAL}"): "number.mine",
        ("button", f"goodwe-stop_inverter-{SERIAL}"): "button.mine",
    }
    for (domain, unique_id), entity_id in old.items():
        registry.async_get_or_create(
            domain,
            "goodwe",
            unique_id,
            suggested_object_id=entity_id.split(".")[1],
            config_entry=entry,
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for entity_id in old.values():
        assert hass.states.get(entity_id) is not None, entity_id


@pytest.mark.parametrize(
    ("version", "state"),
    [(1, ConfigEntryState.LOADED), (3, ConfigEntryState.MIGRATION_ERROR)],
)
async def test_migration(hass, entry, connect, version, state):
    hass.config_entries.async_update_entry(
        entry, data={"host": HOST, "port": None, "protocol": "TCP"}, version=version
    )
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is state
