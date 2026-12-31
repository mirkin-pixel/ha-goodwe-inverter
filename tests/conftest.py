"""Fixtures: a real DT object of the library, answering without a network."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

from goodwe.dt import DT
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant

SERIAL = "54000DTS00000000"
HOST = "192.0.2.10"

# Read from a GW4K-DT with one string and no meter, early on a winter morning.
VALUES: dict[str, Any] = {
    "timestamp": datetime(2026, 12, 30, 10, 25, 45),
    "vpv1": 434.8, "ipv1": 0.2, "ppv1": 87,
    "vpv2": 0.0, "ipv2": 0.0, "ppv2": 0, "ppv": 87,
    "vline1": 394.5, "vline2": 395.7, "vline3": 394.7,
    "vgrid1": 227.2, "vgrid2": 227.5, "vgrid3": 229.3,
    "igrid1": 0.6, "igrid2": 0.6, "igrid3": 0.6,
    "fgrid1": 50.02, "fgrid2": 50.01, "fgrid3": 50.02,
    "pgrid1": 136, "pgrid2": 136, "pgrid3": 138,
    "total_inverter_power": 126, "work_mode": 1, "work_mode_label": "Normal",
    "error_codes": 0, "warning_code": 0,
    "apparent_power": 310, "reactive_power": -284, "total_input_power": 0,
    "power_factor": 0.406, "temperature": 34.9, "temperature_heatsink": None,
    "e_day": 0.1, "e_total": 24148.5, "h_total": 21187,
    "safety_country": 20, "safety_country_label": "NL-A", "funbit": 512,
    "vbus": 598.8, "vnbus": 303.3,
    "derating_mode": 0, "derating_mode_label": "", "rssi": 0,
    "meter_active_power": 0, "meter_e_total_exp": 0.0, "meter_e_total_imp": 0.0,
    "meter_comm_status": 0, "meter_comm_label": "", "house_consumption": 87,
    "leakage_current": 0.0,
}  # fmt: skip


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load this integration in every test."""


@pytest.fixture
def all_entities() -> Iterator[None]:
    """Switch on the entities that are off by default."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default", True
    ):
        yield


@pytest.fixture
async def inverter(hass: HomeAssistant) -> DT:
    """Return an inverter with its reading and writing replaced."""
    device = DT(HOST, 502)
    device.serial_number = SERIAL
    device.model_name = "GW4K-DT"
    device.firmware = "23.23.19"
    settings: dict[str, Any] = {"grid_export": 0, "grid_export_limit": 200}

    async def read(setting: str) -> Any:
        if setting not in settings:
            raise ValueError(f'Unknown setting "{setting}"')
        return settings[setting]

    async def write(setting: str, value: Any) -> None:
        settings[setting] = value

    device._sensors = tuple(s for s in device._sensors if s.id_ in VALUES)
    device._settings["grid_export_limit"] = device._DT__settings_three_phase[0]
    device._read_from_socket = AsyncMock(
        return_value=Mock(response_data=lambda: b"410-02052-25")
    )
    device.read_runtime_data = AsyncMock(side_effect=lambda: dict(VALUES))
    device.read_setting = AsyncMock(side_effect=read)
    device.write_setting = AsyncMock(side_effect=write)
    return device


@pytest.fixture
def connect(inverter: DT) -> Iterator[AsyncMock]:
    """Replace the connection made at setup."""
    with patch(
        "custom_components.goodwe.connect", AsyncMock(return_value=inverter)
    ) as mock:
        yield mock


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry as the config flow makes it."""
    entry = MockConfigEntry(
        domain="goodwe",
        title="GoodWe",
        unique_id=SERIAL,
        version=2,
        data={CONF_HOST: HOST, CONF_PORT: 502, "model_family": "DT"},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, entry: MockConfigEntry, connect: AsyncMock
) -> MockConfigEntry:
    """Return the entry, set up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
