"""DataSource protocol and shared types.

Mirrors the protocol in system-design spec §3.1:

    class DataSource(Protocol):
        id: str
        version: str
        cadence: timedelta
        license: LicenseInfo
        def fetch(self, since: datetime) -> Iterator[RawRecord]: ...
        def health_check(self) -> HealthStatus: ...
        def schema(self) -> RecordSchema: ...

For MVP we only need `id`, `fetch`, and `persist` — the heavier protocol
(schema contracts, health checks) can come in when Dagster is wired up.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Observation:
    """A single scalar reading for an entity at a time."""
    ts: date
    entity_id: str           # ISO-3166 alpha-3 for countries; "WORLD" for price
    commodity_id: str        # 'crude_oil', etc.
    metric: str              # 'production', 'price', 'stocks'
    value: float
    unit: str
    source_id: str


@dataclass(frozen=True)
class Flow:
    """A directed bilateral flow over a period."""
    period_start: date
    period_end: date
    source_entity: str
    dest_entity: str
    commodity_id: str
    volume: float
    unit: str
    source_id: str


@dataclass(frozen=True)
class FetchResult:
    """Return value from a source fetch."""
    observations: list[Observation] = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)


class DataSource(Protocol):
    id: str
    version: str

    def fetch(self, since: date | None = None) -> FetchResult:
        """Pull data from the upstream API. `since` may be used to bound the
        window; adapters are free to ignore it for small series."""
        ...


def monthly_iso_to_date(period: str) -> date:
    """Parse 'YYYY-MM' → date (first of month)."""
    y, m = period.split("-")
    return date(int(y), int(m), 1)


def annual_iso_to_date(period: str) -> date:
    """Parse 'YYYY' → date (Jan 1)."""
    return date(int(period), 1, 1)


def period_end_of_month(d: date) -> date:
    """Return the last day of d's month without pulling in dateutil."""
    if d.month == 12:
        return date(d.year, 12, 31)
    next_month = date(d.year, d.month + 1, 1)
    return date.fromordinal(next_month.toordinal() - 1)


def dedupe_observations(items: Iterable[Observation]) -> list[Observation]:
    """Keep the last occurrence per (ts, entity_id, commodity_id, metric).
    Upstream APIs occasionally return duplicates; we want deterministic rows."""
    seen: dict[tuple, Observation] = {}
    for o in items:
        seen[(o.ts, o.entity_id, o.commodity_id, o.metric)] = o
    return list(seen.values())
