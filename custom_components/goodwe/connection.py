"""Finding and opening the connection to an inverter."""

from __future__ import annotations

import asyncio

from goodwe import Inverter, InverterError, connect
from goodwe.const import GOODWE_TCP_PORT, GOODWE_UDP_PORT

from .const import SUPPORTED_FAMILY

TCP_CHECK_TIMEOUT = 3


class UnsupportedInverterError(InverterError):
    """The inverter answers, but is not of the DT family."""


def check_family(inverter: Inverter) -> None:
    """Refuse an inverter this integration does not know how to handle."""
    if type(inverter).__name__ != SUPPORTED_FAMILY:
        raise UnsupportedInverterError(inverter.model_name or "unknown")


async def async_read_arm_version(inverter: Inverter) -> str | None:
    """Return the full ARM firmware version, where the inverter gives it."""
    try:
        response = await inverter._read_from_socket(inverter._read_command(30221, 6))
        version = response.response_data().decode("ascii").strip("\x00 ")
    except InverterError, OSError, UnicodeDecodeError:
        return None
    return version if version.isprintable() and version else None


async def _port_open(host: str) -> bool:
    """Return whether Modbus TCP is open, as the library is slow to find out."""
    try:
        async with asyncio.timeout(TCP_CHECK_TIMEOUT):
            _, writer = await asyncio.open_connection(host, GOODWE_TCP_PORT)
    except OSError:
        return False
    writer.close()
    return True


async def async_detect(host: str) -> tuple[Inverter, int]:
    """Find the inverter over Modbus TCP, or else over UDP."""
    if await _port_open(host):
        try:
            inverter = await connect(host, GOODWE_TCP_PORT, timeout=2, retries=2)
        except InverterError, OSError:
            pass
        else:
            check_family(inverter)
            return inverter, GOODWE_TCP_PORT
    try:
        inverter = await connect(host, GOODWE_UDP_PORT, timeout=1, retries=2)
    except OSError as err:
        raise InverterError(str(err)) from err
    check_family(inverter)
    return inverter, GOODWE_UDP_PORT
