"""Thin SQLite connection helper + upsert primitives."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

from ..adapters.base import Flow, Observation


def init_schema(conn: sqlite3.Connection) -> None:
    schema = (Path(__file__).with_name("schema.sql")).read_text()
    conn.executescript(schema)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def upsert_data_source(
    conn: sqlite3.Connection, source_id: str, display_name: str, url: str = ""
) -> None:
    conn.execute(
        """
        INSERT INTO data_sources(source_id, display_name, url)
        VALUES (?, ?, ?)
        ON CONFLICT(source_id) DO UPDATE SET
          display_name = excluded.display_name,
          url          = excluded.url
        """,
        (source_id, display_name, url),
    )


def upsert_commodity(
    conn: sqlite3.Connection,
    commodity_id: str,
    display_name: str,
    unit_primary: str,
    hs_codes: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO commodities(commodity_id, display_name, unit_primary, hs_codes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(commodity_id) DO UPDATE SET
          display_name = excluded.display_name,
          unit_primary = excluded.unit_primary,
          hs_codes     = excluded.hs_codes
        """,
        (commodity_id, display_name, unit_primary, hs_codes),
    )


def upsert_entity(
    conn: sqlite3.Connection,
    entity_id: str,
    entity_type: str,
    display_name: str,
    lat: float | None = None,
    lon: float | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO entities(entity_id, type, display_name, lat, lon)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(entity_id) DO UPDATE SET
          type         = excluded.type,
          display_name = excluded.display_name,
          lat          = COALESCE(excluded.lat, entities.lat),
          lon          = COALESCE(excluded.lon, entities.lon)
        """,
        (entity_id, entity_type, display_name, lat, lon),
    )


def upsert_observations(
    conn: sqlite3.Connection, observations: Iterable[Observation]
) -> int:
    rows = [
        (o.ts.isoformat(), o.entity_id, o.commodity_id, o.metric,
         o.value, o.unit, o.source_id)
        for o in observations
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT INTO observations(ts, entity_id, commodity_id, metric, value, unit, source_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ts, entity_id, commodity_id, metric) DO UPDATE SET
          value       = excluded.value,
          unit        = excluded.unit,
          source_id   = excluded.source_id,
          ingested_at = datetime('now')
        """,
        rows,
    )
    return len(rows)


def upsert_flows(conn: sqlite3.Connection, flows: Iterable[Flow]) -> int:
    rows = [
        (f.period_start.isoformat(), f.period_end.isoformat(),
         f.source_entity, f.dest_entity, f.commodity_id,
         f.volume, f.unit, f.source_id)
        for f in flows
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT INTO flows(period_start, period_end, source_entity, dest_entity,
                          commodity_id, volume, unit, source_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(period_start, source_entity, dest_entity, commodity_id) DO UPDATE SET
          period_end  = excluded.period_end,
          volume      = excluded.volume,
          unit        = excluded.unit,
          source_id   = excluded.source_id,
          ingested_at = datetime('now')
        """,
        rows,
    )
    return len(rows)
