"""Tests for the actions, the diagnostics and the translations."""

import json
from pathlib import Path

import pytest
from pytest_homeassistant.common import async_mock_service

from custom_components.goodwe.diagnostics import async_get_config_entry_diagnostics
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr

from .conftest import HOST, SERIAL


@pytest.fixture
def device_id(hass, loaded):
    registry = dr.async_get(hass)
    return dr.async_entries_for_config_entry(registry, loaded.entry_id)[0].id


async def get(hass, device_id, parameter, **extra):
    return await hass.services.async_call(
        "goodwe",
        "get_parameter",
        {"device_id": device_id, "parameter": parameter, **extra},
        blocking=True,
        return_response=not extra,
    )


async def test_get(hass, device_id, inverter):
    assert (await get(hass, device_id, "grid_export_limit"))["value"] == 200
    await inverter.write_setting("time", object())
    assert isinstance((await get(hass, device_id, "time"))["value"], str)
    with pytest.raises(HomeAssistantError):
        await get(hass, device_id, "nonsense")
    with pytest.raises(ServiceValidationError):
        await get(hass, "nonsense", "grid_export")


async def test_get_into_helper(hass, device_id):
    calls = async_mock_service(hass, "input_number", "set_value")
    await get(hass, device_id, "grid_export_limit", entity_id="input_number.limit")
    assert calls[0].data == {"entity_id": "input_number.limit", "value": 200}


async def test_set(hass, device_id, inverter):
    await hass.services.async_call(
        "goodwe",
        "set_parameter",
        {"device_id": device_id, "parameter": "shadow_scan_pv1", "value": "1"},
        blocking=True,
    )
    inverter.write_setting.assert_called_with("shadow_scan_pv1", 1)


async def test_diagnostics_are_anonymous(hass, loaded):
    text = json.dumps(await async_get_config_entry_diagnostics(hass, loaded))
    assert HOST not in text
    assert SERIAL not in text
    assert "GW4K-DT" in text


def test_translations(inverter):
    folder = Path("custom_components/goodwe")
    strings = json.loads((folder / "strings.json").read_text("utf-8"))
    english = json.loads((folder / "translations/en.json").read_text("utf-8"))
    dutch = json.loads((folder / "translations/nl.json").read_text("utf-8"))

    def keys(node, path=""):
        if not isinstance(node, dict):
            return {path}
        return set().union(*(keys(v, f"{path}.{k}") for k, v in node.items()))

    assert strings == english
    assert keys(english) == keys(dutch)
    named = set(english["entity"]["sensor"])
    assert {s.id_ for s in inverter.sensors()} <= named
