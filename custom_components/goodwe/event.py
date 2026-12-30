"""Events of the GoodWe integration."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.event import EventEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import GoodweConfigEntry, GoodweCoordinator, GoodweData
from .entity import GoodweEntity

PARALLEL_UPDATES = 0

FAULT = "fault"
DERATING = "derating"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GoodweConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the event log."""
    async_add_entities([GoodweProblemLog(entry.runtime_data)])


def _problems(data: GoodweData) -> dict[tuple[str, str], None]:
    """Return every active problem as its kind and reason."""
    faults = data.errors or (["unknown"] if data.status == FAULT else [])
    return dict.fromkeys(
        [(FAULT, reason) for reason in faults]
        + [(DERATING, reason) for reason in data.derating]
    )


class GoodweProblemLog(GoodweEntity, EventEntity):
    """Records when a fault or limitation starts and ends."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_event_types = [
        f"{kind}_{edge}" for kind in (FAULT, DERATING) for edge in ("started", "ended")
    ]

    def __init__(self, coordinator: GoodweCoordinator) -> None:
        """Initialize the log."""
        super().__init__(coordinator, "problem_log")
        self._active: dict[tuple[str, str], datetime] = {}

    async def async_added_to_hass(self) -> None:
        """Record what is wrong already."""
        await super().async_added_to_hass()
        self._handle_coordinator_update()

    @property
    def available(self) -> bool:
        """Return True, as the last event stays true."""
        return True

    @callback
    def _handle_coordinator_update(self) -> None:
        """Record every difference with the previous reading."""
        if not self.coordinator.last_update_success:
            return
        now = dt_util.utcnow()
        current = _problems(self.coordinator.data)
        for problem in [p for p in self._active if p not in current]:
            seconds = round((now - self._active.pop(problem)).total_seconds())
            self._record(problem, "ended", duration=seconds)
        for problem in [p for p in current if p not in self._active]:
            self._active[problem] = now
            self._record(problem, "started")

    def _record(self, problem: tuple[str, str], edge: str, **extra: int) -> None:
        """Fire one event."""
        kind, reason = problem
        self._trigger_event(f"{kind}_{edge}", {"reason": reason, **extra})
        self.async_write_ha_state()
