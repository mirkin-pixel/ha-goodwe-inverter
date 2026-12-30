"""Tests for the config, reconfigure and options flows."""

from unittest.mock import AsyncMock, patch

from goodwe import InverterError
from goodwe.et import ET
import pytest

from custom_components.goodwe.connection import UnsupportedInverterError, async_detect
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from .conftest import HOST, SERIAL

DETECT = "custom_components.goodwe.config_flow.async_detect"


async def start(hass):
    return await hass.config_entries.flow.async_init(
        "goodwe", context={"source": SOURCE_USER}
    )


async def test_user(hass, inverter, connect):
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    with patch(DETECT, AsyncMock(return_value=(inverter, 502))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": f" {HOST} "}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": HOST, "port": 502, "model_family": "DT"}
    assert result["result"].unique_id == SERIAL


@pytest.mark.parametrize(
    ("error", "shown"),
    [
        (InverterError("x"), "cannot_connect"),
        (UnsupportedInverterError("GW10K-ET"), "unsupported"),
        (RuntimeError("x"), "unknown"),
    ],
)
async def test_user_error_then_recovers(hass, inverter, connect, error, shown):
    result = await start(hass)
    with patch(DETECT, AsyncMock(side_effect=error)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": HOST}
        )
    assert result["errors"] == {"base": shown}
    with patch(DETECT, AsyncMock(return_value=(inverter, 502))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": HOST}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_twice(hass, inverter, entry):
    result = await start(hass)
    with patch(DETECT, AsyncMock(return_value=(inverter, 502))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": HOST}
        )
    assert result["reason"] == "already_configured"


async def test_reconfigure_wins_from_old_options(hass, inverter, loaded, connect):
    hass.config_entries.async_update_entry(
        loaded, options={"host": "192.0.2.99", "protocol": "UDP", "scan_interval": 30}
    )
    result = await loaded.start_reconfigure_flow(hass)
    with patch(DETECT, AsyncMock(return_value=(inverter, 502))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.20"}
        )
        await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert loaded.data["host"] == "192.0.2.20"
    assert loaded.options == {"scan_interval": 30}
    assert connect.call_args.args == ("192.0.2.20", 502)


async def test_reconfigure_other_inverter(hass, inverter, loaded):
    other = AsyncMock(serial_number="ANOTHER")
    result = await loaded.start_reconfigure_flow(hass)
    with patch(DETECT, AsyncMock(return_value=(other, 502))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.20"}
        )
    assert result["reason"] == "another_inverter"
    assert loaded.data["host"] == HOST


async def test_reconfigure_error(hass, loaded):
    result = await loaded.start_reconfigure_flow(hass)
    with patch(DETECT, AsyncMock(side_effect=InverterError("x"))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.20"}
        )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_keep_what_they_do_not_show(hass, loaded, connect):
    hass.config_entries.async_update_entry(loaded, options={"host": HOST})
    result = await hass.config_entries.options.async_init(loaded.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "scan_interval": 30,
            "voltage_warning": 250,
            "network_timeout": 4,
            "network_retries": 0,
            "modbus_id": 0,
            "keep_alive": True,
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded.options["host"] == HOST
    assert loaded.runtime_data.awake_interval.total_seconds() == 30
    assert connect.call_args.kwargs["retries"] == 0
    assert connect.call_args.kwargs["timeout"] == 4


CONNECTION = "custom_components.goodwe.connection"


async def test_detect_tcp_and_udp(hass, inverter):
    with (
        patch(f"{CONNECTION}._port_open", AsyncMock(return_value=True)),
        patch(f"{CONNECTION}.connect", AsyncMock(return_value=inverter)),
    ):
        assert await async_detect(HOST) == (inverter, 502)
    with (
        patch(f"{CONNECTION}._port_open", AsyncMock(return_value=True)),
        patch(
            f"{CONNECTION}.connect",
            AsyncMock(side_effect=[InverterError("x"), inverter]),
        ),
    ):
        assert await async_detect(HOST) == (inverter, 8899)
    with (
        patch(f"{CONNECTION}._port_open", AsyncMock(return_value=False)),
        patch(f"{CONNECTION}.connect", AsyncMock(side_effect=OSError)),
        pytest.raises(InverterError),
    ):
        await async_detect(HOST)


async def test_detect_refuses_other_family(hass):
    with (
        patch(f"{CONNECTION}._port_open", AsyncMock(return_value=False)),
        patch(f"{CONNECTION}.connect", AsyncMock(return_value=ET(HOST, 8899))),
        pytest.raises(UnsupportedInverterError),
    ):
        await async_detect(HOST)


async def test_port_check(hass):
    from unittest.mock import MagicMock

    from custom_components.goodwe.connection import _port_open

    opened = AsyncMock(return_value=(None, MagicMock()))
    with patch("asyncio.open_connection", opened):
        assert await _port_open(HOST)
    for error in (ConnectionRefusedError, TimeoutError):
        with patch("asyncio.open_connection", AsyncMock(side_effect=error)):
            assert not await _port_open(HOST)
