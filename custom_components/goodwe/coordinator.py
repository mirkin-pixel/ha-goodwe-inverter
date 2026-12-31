"""Polling of the inverter, and writing to it."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import Any

from goodwe import Inverter, InverterError
from goodwe.const import DERATING_MODE_CODES, ERROR_CODES

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.sun import get_astral_location
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_FAILURES,
    POLLED_SETTINGS,
    SETTINGS_INTERVAL,
    SLEEP_ELEVATION,
    SLEEP_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type GoodweConfigEntry = ConfigEntry[GoodweCoordinator]

STATUS_SLEEPING = "sleeping"
STATUSES = {0: "waiting", 1: "normal", 2: "fault", 4: "checking"}

DAILY_TOTAL = "e_day"
LIFETIME_TOTAL = "e_total"
# Counters keep their value when the inverter is off.
KEPT_ASLEEP = (DAILY_TOTAL, LIFETIME_TOTAL, "h_total")
# What an inverter that is off delivers is known without asking: nothing.
ZERO_ASLEEP = (
    "ppv", "ppv1", "ppv2", "ppv3", "ppv4",
    "ipv1", "ipv2", "ipv3", "ipv4",
    "pgrid1", "pgrid2", "pgrid3",
    "igrid1", "igrid2", "igrid3",
    "total_inverter_power", "apparent_power", "reactive_power",
)  # fmt: skip
METER_COMM_STATUS = "meter_comm_status"
PHASES = {"L1": "vgrid1", "L2": "vgrid2", "L3": "vgrid3"}


@dataclass(frozen=True)
class GoodweData:
    """One reading of the inverter."""

    values: dict[str, Any]
    read_at: datetime
    asleep: bool = False
    settings: dict[str, Any] = field(default_factory=dict)

    @property
    def status(self) -> str | None:
        """Return what the inverter is doing."""
        if self.asleep:
            return STATUS_SLEEPING
        return STATUSES.get(self.values.get("work_mode", -1))

    @property
    def voltages(self) -> dict[str, float]:
        """Return the grid voltage of every phase that has one."""
        return {
            phase: self.values[key]
            for phase, key in PHASES.items()
            if self.values.get(key)
        }

    @property
    def errors(self) -> list[str]:
        """Return the active faults, named."""
        return _named_bits(self.values.get("error_codes"), ERROR_CODES)

    @property
    def derating(self) -> list[str]:
        """Return the reasons the inverter holds back, named."""
        return _named_bits(self.values.get("derating_mode"), DERATING_MODE_CODES)


def _named_bits(value: int | None, names: dict[int, str]) -> list[str]:
    """Name every bit that is set; an unnamed one is given by its number."""
    if not value or value < 0:
        return []
    return [names.get(bit) or f"bit {bit}" for bit in range(32) if value >> bit & 1]


class GoodweCoordinator(DataUpdateCoordinator[GoodweData]):
    """Polls the inverter, and knows a sleeping one from a broken one."""

    config_entry: GoodweConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: GoodweConfigEntry, inverter: Inverter
    ) -> None:
        """Initialize the coordinator."""
        self.awake_interval = timedelta(
            seconds=entry.options.get(CONF_SCAN_INTERVAL) or DEFAULT_SCAN_INTERVAL
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=self.awake_interval,
        )
        self.inverter = inverter
        self.arm_version: str | None = None
        self._failures = 0
        self._lock = asyncio.Lock()
        self._settings: dict[str, Any] = {}
        self._settings_read_at: datetime | None = None
        self._has_meter_block: bool | None = None

    async def _async_update_data(self) -> GoodweData:
        """Read the inverter."""
        try:
            async with self._lock:
                values = await self._read_values()
                await self._read_settings_when_due()
        except (InverterError, OSError) as err:
            return self._without_answer(err)

        self._failures = 0
        self.update_interval = self.awake_interval
        return GoodweData(values, dt_util.now(), settings=dict(self._settings))

    async def _read_values(self) -> dict[str, Any]:
        """Read the current values, minus those that are glitches."""
        values: dict[str, Any] = await self.inverter.read_runtime_data()
        has_block = METER_COMM_STATUS in values
        if self._has_meter_block is None:
            self._has_meter_block = has_block
        elif self._has_meter_block and not has_block:
            # One lost packet makes the library give up on this block for good.
            self.inverter._has_meter = True
        # A total of zero at startup would upset the energy dashboard.
        if self.data and not values.get(LIFETIME_TOTAL):
            values[LIFETIME_TOTAL] = self.data.values.get(LIFETIME_TOTAL)
        return values

    async def _read_settings_when_due(self) -> None:
        """Read the settings now and then, as the app can change them too."""
        now = dt_util.utcnow()
        if self._settings_read_at and now - self._settings_read_at < SETTINGS_INTERVAL:
            return
        for setting in POLLED_SETTINGS:
            await self._read_setting(setting)
        self._settings_read_at = now

    async def _read_setting(self, setting: str) -> None:
        """Read one setting, keeping what was known when that fails."""
        try:
            value = await self.inverter.read_setting(setting)
        except (InverterError, OSError, ValueError) as err:
            _LOGGER.debug("Could not read setting %s: %s", setting, err)
            return
        if value is not None:
            self._settings[setting] = value

    def _without_answer(self, err: Exception) -> GoodweData:
        """Decide what silence means: a hiccup, the night, or a problem."""
        self._failures += 1
        last = self.data
        if last is None:
            raise UpdateFailed(str(err)) from err
        if last.asleep:
            if self._sun_is_low():
                return self._sleeping(last)
        elif self._failures < MAX_FAILURES:
            return last
        elif self._sun_is_low():
            self.update_interval = SLEEP_INTERVAL
            return self._sleeping(last)
        raise UpdateFailed(str(err)) from err

    def _sun_is_low(self) -> bool:
        """Return whether there is too little sun to expect an answer."""
        location, elevation = get_astral_location(self.hass)
        return location.solar_elevation(dt_util.utcnow(), elevation) < SLEEP_ELEVATION

    def _sleeping(self, last: GoodweData) -> GoodweData:
        """Return what is true of an inverter that is off."""
        values = {key: last.values[key] for key in KEPT_ASLEEP if key in last.values}
        values.update({key: 0 for key in ZERO_ASLEEP if key in last.values})
        # The inverter resets this itself, but only once it wakes up.
        if DAILY_TOTAL in values and last.read_at.date() != dt_util.now().date():
            values[DAILY_TOTAL] = 0
        return GoodweData(values, last.read_at, asleep=True, settings=last.settings)

    async def async_read_parameter(self, parameter: str) -> Any:
        """Read any setting by name."""
        try:
            async with self._lock:
                return await self.inverter.read_setting(parameter)
        except (InverterError, OSError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="read_failed",
                translation_placeholders={"parameter": parameter, "error": str(err)},
            ) from err

    async def async_write(self, setting: str, value: Any) -> None:
        """Write a setting, then read back what the inverter made of it."""
        if self.data.asleep:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="asleep"
            )
        try:
            async with self._lock:
                await self.inverter.write_setting(setting, value)
                if setting in POLLED_SETTINGS:
                    self._settings[setting] = value
                    await self._read_setting(setting)
        except (InverterError, OSError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"parameter": setting, "error": str(err)},
            ) from err
        # Not async_set_updated_data: a write says nothing about the readings.
        self.data = GoodweData(
            self.data.values, self.data.read_at, settings=dict(self._settings)
        )
        self.async_update_listeners()
