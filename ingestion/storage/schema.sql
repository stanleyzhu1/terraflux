-- TerraFlux MVP SQLite schema.
-- Mirrors the analytics schema in system-design spec §4, translated to
-- SQLite types. PostGIS geometry / TimescaleDB hypertables are v1+ concerns;
-- for MVP data volumes (~60k observations) vanilla SQLite is sufficient.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- Dimensions ----------------------------------------------------------------

CREATE TABLE IF NOT EXISTS entities (
  entity_id     TEXT PRIMARY KEY,
  type          TEXT NOT NULL,
  display_name  TEXT NOT NULL,
  lat           REAL,
  lon           REAL,
  metadata      TEXT                     -- JSON
);

CREATE TABLE IF NOT EXISTS commodities (
  commodity_id  TEXT PRIMARY KEY,
  display_name  TEXT NOT NULL,
  unit_primary  TEXT NOT NULL,
  hs_codes      TEXT,                    -- CSV
  metadata      TEXT
);

CREATE TABLE IF NOT EXISTS data_sources (
  source_id     TEXT PRIMARY KEY,
  display_name  TEXT NOT NULL,
  license       TEXT,                    -- JSON
  cadence_seconds INTEGER,
  url           TEXT
);

-- Facts ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS observations (
  ts           TEXT NOT NULL,            -- ISO-8601 date
  entity_id    TEXT NOT NULL REFERENCES entities(entity_id),
  commodity_id TEXT NOT NULL REFERENCES commodities(commodity_id),
  metric       TEXT NOT NULL,            -- 'production_kbd', 'price_brent'
  value        REAL NOT NULL,
  unit         TEXT NOT NULL,
  source_id    TEXT NOT NULL REFERENCES data_sources(source_id),
  ingested_at  TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (ts, entity_id, commodity_id, metric)
);
CREATE INDEX IF NOT EXISTS idx_obs_cm_metric_ts ON observations(commodity_id, metric, ts);
CREATE INDEX IF NOT EXISTS idx_obs_entity_cm_ts  ON observations(entity_id, commodity_id, ts);

CREATE TABLE IF NOT EXISTS flows (
  period_start   TEXT NOT NULL,
  period_end     TEXT NOT NULL,
  source_entity  TEXT NOT NULL REFERENCES entities(entity_id),
  dest_entity    TEXT NOT NULL REFERENCES entities(entity_id),
  commodity_id   TEXT NOT NULL REFERENCES commodities(commodity_id),
  volume         REAL NOT NULL,
  unit           TEXT NOT NULL,
  source_id      TEXT NOT NULL REFERENCES data_sources(source_id),
  ingested_at    TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (period_start, source_entity, dest_entity, commodity_id)
);
CREATE INDEX IF NOT EXISTS idx_flows_cm_period ON flows(commodity_id, period_start);
CREATE INDEX IF NOT EXISTS idx_flows_src       ON flows(source_entity, commodity_id, period_start);
CREATE INDEX IF NOT EXISTS idx_flows_dst       ON flows(dest_entity,   commodity_id, period_start);

-- Editorial (stubs for MVP) -------------------------------------------------

CREATE TABLE IF NOT EXISTS events (
  event_id       TEXT PRIMARY KEY,
  ts             TEXT NOT NULL,
  headline       TEXT NOT NULL,
  body           TEXT NOT NULL,
  category       TEXT NOT NULL,
  severity       INTEGER NOT NULL,
  commodity_ids  TEXT,                   -- CSV
  entity_ids     TEXT,                   -- CSV
  sources        TEXT                    -- JSON array
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
