"""Tests for the grid voltage, the problem log and own use."""

from goodwe import InverterError
import pytest

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr

from .conftest import VALUES
from .test_entities import poll, state


def answer(inverter, **values):
    inverter.read_runtime_data.side_effect = lambda: {**VALUES, **values}


async def test_voltage_warning(hass, loaded, inverter, freezer):
    assert state(hass, "sensor", "grid_voltage_highest").state == "229.3"
    for voltage, expected in ((250.1, "on"), (248.5, "on"), (247.9, "off")):
        answer(inverter, vgrid2=voltage)
        await poll(hass, freezer)
        assert state(hass, "binary_sensor", "grid_voltage_high").state == expected
        assert state(hass, "sensor", "grid_voltage_highest").state == str(voltage)
    answer(inverter, vgrid2=249.5)
    await poll(hass, freezer)
    assert state(hass, "binary_sensor", "grid_voltage_high").state == "off"


async def test_voltage_limit_is_an_option(hass, entry, connect):
    hass.config_entries.async_update_entry(entry, options={"voltage_warning": 230})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    warning = state(hass, "binary_sensor", "grid_voltage_high")
    assert warning.state == "off"
    assert warning.attributes["limit"] == 230


async def test_problem_log(hass, loaded, inverter, freezer):
    assert state(hass, "event", "problem_log").state == "unknown"
    answer(inverter, error_codes=1 << 17)
    await poll(hass, freezer)
    log = state(hass, "event", "problem_log")
    assert log.attributes["event_type"] == "fault_started"
    assert log.attributes["reason"] == "Vac Failure"

    inverter.read_runtime_data.side_effect = InverterError("silence")
    await poll(hass, freezer)
    assert state(hass, "event", "problem_log").state == log.state

    answer(inverter, derating_mode=1 << 9)
    await poll(hass, freezer)
    assert state(hass, "event", "problem_log").attributes["event_type"] == (
        "derating_started"
    )
    answer(inverter)
    await poll(hass, freezer)
    log = state(hass, "event", "problem_log")
    assert log.attributes["event_type"] == "derating_ended"
    assert log.attributes["duration"] == 61


async def test_fault_without_a_code(hass, loaded, inverter, freezer):
    answer(inverter, work_mode=2)
    await poll(hass, freezer)
    assert state(hass, "event", "problem_log").attributes["reason"] == "unknown"


@pytest.fixture
async def own_use(hass, entry, connect, inverter):
    answer(inverter, total_inverter_power=2000)
    hass.states.async_set("sensor.taken", "0", {"unit_of_measurement": "kW"})
    hass.states.async_set("sensor.returned", "1.5", {"unit_of_measurement": "kW"})
    options = {
        "grid_import_entity": "sensor.taken",
        "grid_export_entity": "sensor.returned",
    }
    hass.config_entries.async_update_entry(entry, options=options)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def shown(hass):
    keys = ("home_consumption", "own_use", "own_use_share")
    return [state(hass, "sensor", key).state for key in keys]


async def test_own_use(hass, own_use):
    assert [float(value) for value in shown(hass)] == [500, 500, 25]
    hass.states.async_set("sensor.returned", "0", {"unit_of_measurement": "kW"})
    hass.states.async_set("sensor.taken", "300", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    assert [float(value) for value in shown(hass)] == [2300, 2000, 100]


async def test_own_use_without_sun_or_meter(hass, own_use, inverter, freezer):
    answer(inverter, total_inverter_power=0)
    hass.states.async_set("sensor.returned", "0", {"unit_of_measurement": "kW"})
    hass.states.async_set("sensor.taken", "0.4", {"unit_of_measurement": "kW"})
    await poll(hass, freezer)
    home, own, share = shown(hass)
    assert (float(home), float(own), share) == (400, 0, "unknown")
    for value in ("unavailable", None):
        if value is None:
            hass.states.async_remove("sensor.taken")
        else:
            hass.states.async_set("sensor.taken", value)
        await hass.async_block_till_done()
        assert shown(hass) == ["unavailable"] * 3


async def test_one_signed_sensor(hass, own_use):
    hass.states.async_set("sensor.net", "-1200", {"unit_of_measurement": "W"})
    hass.config_entries.async_update_entry(
        own_use, options={"grid_import_entity": "sensor.net"}
    )
    await hass.config_entries.async_reload(own_use.entry_id)
    await hass.async_block_till_done()
    assert [float(value) for value in shown(hass)] == [800, 800, 40]


async def test_grid_options(hass, own_use):
    base = {
        "scan_interval": 10,
        "voltage_warning": 250,
        "network_timeout": 2,
        "network_retries": 3,
        "modbus_id": 0,
        "keep_alive": False,
    }
    flow = hass.config_entries.options
    result = await flow.async_init(own_use.entry_id)
    result = await flow.async_configure(
        result["flow_id"], {**base, "grid_export_entity": "sensor.returned"}
    )
    assert result["errors"] == {"grid_import_entity": "import_missing"}
    result = await flow.async_configure(result["flow_id"], base)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "grid_import_entity" not in own_use.options


async def test_arm_version(hass, loaded):
    device = dr.async_entries_for_config_entry(dr.async_get(hass), loaded.entry_id)[0]
    assert device.sw_version == "23.23.19 / 410-02052-25"


@pytest.mark.parametrize("reply", [InverterError("x"), b"\xff\xff", b"\x00\x00"])
async def test_no_arm_version(hass, entry, connect, inverter, reply):
    socket = inverter._read_from_socket
    if isinstance(reply, bytes):
        socket.return_value.response_data = lambda: reply
    else:
        socket.side_effect = reply
    assert await hass.config_entries.async_setup(entry.entry_id)
    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    assert device.sw_version == "23.23.19"
