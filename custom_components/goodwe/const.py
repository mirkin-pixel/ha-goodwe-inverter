"""Constants for the GoodWe integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "goodwe"
DEFAULT_NAME = "GoodWe"
SUPPORTED_FAMILY = "DT"

# Same names as the integrations this one replaces.
CONF_KEEP_ALIVE = "keep_alive"
CONF_MODBUS_ID = "modbus_id"
CONF_MODEL_FAMILY = "model_family"
CONF_NETWORK_RETRIES = "network_retries"
CONF_NETWORK_TIMEOUT = "network_timeout"

CONF_VOLTAGE_WARNING = "voltage_warning"
CONF_GRID_IMPORT = "grid_import_entity"
CONF_GRID_EXPORT = "grid_export_entity"

DEFAULT_VOLTAGE_WARNING = 250
# Keeps the warning from flapping around the limit.
VOLTAGE_HYSTERESIS = 2

DEFAULT_KEEP_ALIVE = False
DEFAULT_MODBUS_ID = 0
DEFAULT_NETWORK_RETRIES = 3
DEFAULT_NETWORK_TIMEOUT = 2
DEFAULT_SCAN_INTERVAL = 10

# How often to look for an inverter that went to sleep with the sun.
SLEEP_INTERVAL = timedelta(minutes=1)
SETTINGS_INTERVAL = timedelta(minutes=5)
# Isolated failures are normal over Wi-Fi; only a streak means something.
MAX_FAILURES = 3
# Below this the panels may not give enough to keep the inverter awake.
SLEEP_ELEVATION = 5.0

SETTING_EXPORT_ENABLED = "grid_export"
SETTING_EXPORT_LIMIT = "grid_export_limit"
POLLED_SETTINGS = (SETTING_EXPORT_ENABLED, SETTING_EXPORT_LIMIT)
