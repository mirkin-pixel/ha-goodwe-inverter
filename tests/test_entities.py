"""Tests for the readings, the night, and the controls."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from goodwe import InverterError
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .conftest import SERIAL, VALUES

LOW = "custom_components.goodwe.coordinator.GoodweCoordinator._sun_is_low"


def state(hass, domain, key):
    entity_id = er.async_get(hass).async_get_entity_id(
        domain, "goodwe", f"goodwe-{key}-{SERIAL}"
    ) or er.async_get(hass).async_get_entity_id(domain, "goodwe", f"{key}-{SERIAL}")
    return hass.states.get(entity_id) if entity_id else None


async def poll(hass, freezer, seconds=61, times=1):
    for _ in range(times):
        freezer.tick(timedelta(seconds=seconds))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


async def test_readings(hass, loaded):
    assert state(hass, "sensor", "ppv").state == "87"
    assert state(hass, "sensor", "e_total").state == "24148.5"
    assert state(hass, "sensor", "status").state == "normal"
    assert state(hass, "binary_sensor", "connection").state == "on"
    fault = state(hass, "binary_sensor", "fault")
    assert fault.state == "off"
    assert fault.attributes["reasons"] == []


async def test_what_is_not_there(hass, loaded):
    """No meter, no meter sensors; a string without panels stays off."""
    registry = er.async_get(hass)
    ids = {e.unique_id: e for e in registry.entities.values()}
    assert f"goodwe-house_consumption-{SERIAL}" not in ids
    assert ids[f"goodwe-ppv2-{SERIAL}"].disabled
    assert not ids[f"goodwe-ppv1-{SERIAL}"].disabled


async def test_with_meter(hass, entry, connect, inverter):
    inverter.read_runtime_data.side_effect = lambda: {
        **VALUES,
        "meter_comm_status": 1,
        "meter_comm_label": "Normal",
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "sensor", "house_consumption").state == "87"


@pytest.mark.usefixtures("all_entities")
async def test_every_reading(hass, loaded):
    assert state(hass, "sensor", "timestamp").state == "2026-12-30 10:25:45"
    assert state(hass, "sensor", "work_mode_label").state == "Normal"
    assert state(hass, "sensor", "safety_country_label").state == "NL-A"
    assert state(hass, "sensor", "h_total").state == "21187"
    assert state(hass, "sensor", "temperature_heatsink").state == "unknown"


async def test_problems_are_named(hass, loaded, inverter, freezer):
    inverter.read_runtime_data.side_effect = lambda: {
        **VALUES,
        "work_mode": 2,
        "work_mode_label": "surprise",
        "error_codes": 1 << 17 | 1 << 26,
        "derating_mode": 1 << 9,
    }
    await poll(hass, freezer)
    fault = state(hass, "binary_sensor", "fault")
    assert fault.state == "on"
    assert fault.attributes["reasons"] == ["Vac Failure", "bit 26"]
    derating = state(hass, "binary_sensor", "derating")
    assert derating.attributes["reasons"] == ["Overvoltage derating (For GW)"]


async def test_hiccup_then_night_then_morning(hass, loaded, inverter, freezer):
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    zone = ZoneInfo("Europe/Amsterdam")
    freezer.move_to(datetime(2026, 12, 30, 16, 0, tzinfo=zone))
    await poll(hass, freezer)
    inverter.read_runtime_data.side_effect = InverterError("silence")
    with patch(LOW, return_value=True):
        await poll(hass, freezer, times=2)
        assert state(hass, "sensor", "status").state == "normal"
        await poll(hass, freezer)
        assert state(hass, "sensor", "status").state == "sleeping"
        assert state(hass, "sensor", "ppv").state == "0"
        assert state(hass, "sensor", "e_day").state == "0.1"
        assert state(hass, "sensor", "vgrid1").state == "unavailable"
        assert state(hass, "binary_sensor", "fault").state == "unavailable"
        assert state(hass, "binary_sensor", "connection").state == "off"

        with pytest.raises(HomeAssistantError):
            await loaded.runtime_data.async_write("grid_export", 1)
        inverter.write_setting.assert_not_called()

        freezer.move_to(datetime(2026, 12, 31, 0, 1, tzinfo=zone))
        await poll(hass, freezer)
        assert state(hass, "sensor", "e_day").state == "0"
        assert state(hass, "sensor", "e_total").state == "24148.5"

    inverter.read_runtime_data.side_effect = lambda: {**VALUES, "e_total": 0}
    await poll(hass, freezer)
    assert state(hass, "sensor", "status").state == "normal"
    assert state(hass, "sensor", "e_total").state == "24148.5"


async def test_silence_by_day_is_a_problem(hass, loaded, inverter, freezer):
    inverter.read_runtime_data.side_effect = InverterError("silence")
    with patch(LOW, return_value=False):
        await poll(hass, freezer, times=3)
        assert state(hass, "sensor", "ppv").state == "unavailable"
        assert state(hass, "sensor", "e_total").state == "24148.5"
        assert state(hass, "binary_sensor", "connection").state == "off"
    with patch(LOW, return_value=True):
        await poll(hass, freezer)
        assert state(hass, "sensor", "status").state == "sleeping"
    with patch(LOW, return_value=False):
        await poll(hass, freezer)
        assert state(hass, "sensor", "status").state == "unavailable"


async def test_sun(hass, loaded, freezer):
    hass.config.latitude, hass.config.longitude = 52.0, 5.0
    freezer.move_to("2026-12-30 12:00:00+00:00")
    assert not loaded.runtime_data._sun_is_low()
    freezer.move_to("2026-12-30 20:00:00+00:00")
    assert loaded.runtime_data._sun_is_low()


async def test_meter_block_is_asked_for_again(hass, loaded, inverter, freezer):
    inverter._has_meter = False
    inverter.read_runtime_data.side_effect = lambda: {
        k: v for k, v in VALUES.items() if k != "meter_comm_status"
    }
    await poll(hass, freezer)
    assert inverter._has_meter


async def test_export_limit(hass, loaded, inverter, freezer):
    number = state(hass, "number", "grid_export_limit")
    switch = state(hass, "switch", "grid_export_limit_switch")
    assert (number.state, switch.state) == ("200", "off")
    assert number.attributes["unit_of_measurement"] == "%"
    for service, expected in (("turn_on", "on"), ("turn_off", "off")):
        await hass.services.async_call(
            "switch", service, {"entity_id": switch.entity_id}, blocking=True
        )
        assert hass.states.get(switch.entity_id).state == expected
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": number.entity_id, "value": 50},
        blocking=True,
    )
    inverter.write_setting.assert_called_with("grid_export_limit", 50)
    assert hass.states.get(number.entity_id).state == "50"

    # Changed in the app: noticed at the next reading of the settings.
    await inverter.write_setting("grid_export_limit", 70)
    await poll(hass, freezer, seconds=301)
    assert hass.states.get(number.entity_id).state == "70"


async def test_export_limit_in_watts(hass, entry, connect, inverter):
    inverter._settings["grid_export_limit"] = inverter._DT__settings_single_phase[0]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    number = state(hass, "number", "grid_export_limit")
    assert number.attributes["unit_of_measurement"] == "W"


async def test_no_export_limit(hass, entry, connect, inverter):
    inverter.read_setting.side_effect = ValueError("unknown")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "number", "grid_export_limit") is None


@pytest.mark.usefixtures("all_entities")
async def test_buttons(hass, loaded, inverter):
    for key, setting in (("stop_inverter", "stop"), ("start_inverter", "start")):
        entity_id = state(hass, "button", key).entity_id
        await hass.services.async_call(
            "button", "press", {"entity_id": entity_id}, blocking=True
        )
        inverter.write_setting.assert_called_with(setting, 0)
    entity_id = state(hass, "button", "synchronize_clock").entity_id
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id}, blocking=True
    )
    setting, value = inverter.write_setting.call_args.args
    assert setting == "time"
    assert value.tzinfo is None


async def test_write_error(hass, loaded, inverter):
    inverter.write_setting.side_effect = InverterError("refused")
    with pytest.raises(HomeAssistantError):
        await loaded.runtime_data.async_write("grid_export", 1)
    assert state(hass, "switch", "grid_export_limit_switch").state == "off"
