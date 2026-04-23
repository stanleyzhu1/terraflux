# TerraFlux v1 — System Design Spec

**Status:** Draft v0.1
**Author:** Stanley Zhu
**Last updated:** April 22, 2026
**Companion doc:** `terraflux-v1-product-spec.md`

---

## 1. Context and goals

This document specifies the technical architecture for TerraFlux v1. It assumes the product spec as input: a web app for visualizing global resource flows, with layers (oil, electricity, gold), country drill-down, a historical timeline, and editorial events.

**Architectural goals**

1. **Evolvable.** New layers, data sources, renderers, and visual skins can be added without modifying core code. Plugin/manifest-driven wherever possible.
2. **Cloud-agnostic.** The system runs on any major cloud (AWS, GCP, Azure) or smaller providers (Fly.io, Railway, DigitalOcean). No proprietary cloud primitives in the critical path.
3. **Operable by a small team.** One founding engineer plus occasional help should be able to run production. Simplicity over trendy.
4. **Honest about data.** Every number traces to a source with a timestamp. Freshness is visible.
5. **Ready for v2 without rewrite.** Scenario/what-if engine (v2), user accounts (v1.1), and additional data sources should plug into the architecture without structural changes.

**Non-goals**

- Multi-region high availability. Single-region with managed DB replication is fine for v1.
- Real-time streaming pipelines. Batch + incremental refresh is sufficient.
- Mobile-native clients. Web only.
- Sub-100ms API latency. We target sub-500ms p95, not HFT.

---

## 2. High-level architecture

```mermaid
flowchart LR
    subgraph External["External data sources"]
        EIA[EIA API]
        CT[UN Comtrade]
        ENTSO[ENTSO-E]
        IMF[IMF / LBMA / others]
    end

    subgraph Ingestion["Ingestion plane — Python"]
        DG[Dagster orchestrator]
        AD[Source adapters]
        DG --> AD
    end

    subgraph Storage["Storage plane"]
        PG[(Postgres<br/>PostGIS + TimescaleDB)]
        OBJ[(Object store<br/>S3-compatible)]
        RDS[(Redis cache)]
    end

    subgraph Transform["Transform plane"]
        DBT[dbt models<br/>raw → staging → analytics]
    end

    subgraph Serving["Serving plane — Rust"]
        API[GraphQL API<br/>Axum + async-graphql]
        TE[Turn engine]
        EV[Events service]
    end

    subgraph Client["Client — TypeScript"]
        FE[React + deck.gl + MapLibre]
    end

    subgraph Edge["Edge"]
        CDN[Cloudflare CDN]
    end

    subgraph Editorial["Editorial"]
        CMS[MDX in git]
    end

    External --> AD
    AD --> PG
    AD -.raw payloads.-> OBJ
    PG --> DBT
    DBT --> PG
    PG --> API
    PG --> TE
    PG --> EV
    CMS --> API
    API --> RDS
    API <--> FE
    FE --> CDN
    CDN --> FE
```

Three planes:

- **Ingestion** runs on a schedule. Python + Dagster pulls from external sources, lands raw data in Postgres (and optionally snapshots payloads to object store for replay). dbt transforms raw → staging → analytics.
- **Serving** is always-on. Rust GraphQL API reads the analytics schema, caches hot aggregates in Redis, and exposes data to the frontend.
- **Client** is a static SPA served through a CDN; it queries the API for data.

---

## 3. Components

### 3.1 Data ingestion (Python + Dagster)

**Why Python:** Every data science and public-data ecosystem tool is in Python. Source APIs have Python SDKs or well-understood patterns. Our ingestion work is mostly glue code where Python is faster to write and easier to debug than Rust.

**Why Dagster over Airflow or Prefect:** Asset-centric model maps naturally to "oil_production table is built from eia_petroleum_raw." Better local dev experience. First-class dbt integration.

**Key abstractions**

Every external data source implements a `DataSource` protocol:

```python
# ingestion/adapters/base.py
from typing import Protocol, Iterator
from datetime import datetime, timedelta

class DataSource(Protocol):
    id: str                      # "eia_intl_petroleum"
    version: str                 # "v2.1"
    cadence: timedelta           # how often to poll
    license: LicenseInfo         # redistribution rights
    
    def fetch(self, since: datetime) -> Iterator[RawRecord]: ...
    def health_check(self) -> HealthStatus: ...
    def schema(self) -> RecordSchema: ...
```

Adding a new source = writing one class that implements this protocol, registering it in `adapters/__init__.py`, and defining its Dagster asset. No changes to orchestration code.

**Raw → Staging → Analytics pattern (dbt)**

- **raw** schema — landed as-is from source, untouched. Preserves the ability to reprocess after bug fixes.
- **staging** schema — one-to-one cleaned views of raw, typed, normalized, documented.
- **analytics** schema — denormalized facts and dimensions optimized for the API.

Contract tests live with the dbt models (Great Expectations or dbt-expectations). Pipelines fail loudly on schema drift, not silently.

**Reprocessing strategy**

Raw payloads are snapshotted to object store (S3-compatible) before landing in Postgres. When an agency corrects historical data, we can either re-fetch or replay from snapshots. dbt models are idempotent and rebuild from raw.

### 3.2 API server (Rust)

**Stack:** Axum + async-graphql + SQLx + Tokio.

**Why Rust:** Long-running, high-concurrency serving with predictable latency and low memory footprint. Postgres driver (SQLx) has compile-time query checks. The turn engine and future simulation engine benefit from WASM compile targets.

**Why GraphQL over REST:** Frontend queries are highly variadic (layer × date × country × view). REST would require either deep nested paths or a heavy parameter model. GraphQL describes the shape naturally and gives the frontend a single endpoint to reason about.

**Structure**

```
api/
├── src/
│   ├── main.rs               # Axum server bootstrap
│   ├── schema/               # GraphQL types and resolvers
│   │   ├── layer.rs
│   │   ├── country.rs
│   │   ├── timeline.rs
│   │   └── event.rs
│   ├── domain/               # Pure business logic
│   │   ├── flow.rs
│   │   ├── aggregate.rs
│   │   └── turn.rs
│   ├── repository/           # DB adapters (trait-based)
│   │   ├── postgres/
│   │   └── cache/
│   ├── engine/               # Turn engine, later sim engine
│   └── config/
└── Cargo.toml
```

Follows hexagonal architecture: `domain` has no dependencies on the database or HTTP layer. `repository` is trait-based so we can swap Postgres for something else or add a cache-through layer without touching domain code. The eventual scenario engine (v2) slots into `engine/` alongside the turn engine.

**Caching**

- Redis holds precomputed aggregates keyed by `(layer, period, view)`.
- TTL-based invalidation on a schedule matching data update cadence.
- CDN (Cloudflare) caches GET endpoints with appropriate `Cache-Control` headers for anonymous traffic.

### 3.3 Turn engine (Rust)

A lightweight stateful module that owns "what date is the world at" for the current user's view. For v1 this is mostly a thin API around "given a date, return the state at that date." It becomes the heavier brain in v2 when scenarios run against it.

Designed as a pure function now: `fn world_state_at(date: Date) -> WorldState`. No hidden global state. This makes it compilable to WASM later so the same code runs in-browser for scenario simulations in v2.

### 3.4 Events service

v1 is thin — just a GraphQL resolver that reads `events` rows for a given date range and layer. The service exists as a separate module so it can grow into the LLM-narrated daily brief (v2) without ripping it out of the API server.

### 3.5 Frontend (TypeScript + React)

**Stack:** React 18, TypeScript, Vite, deck.gl, MapLibre GL, Zustand (local state), urql (GraphQL client), Tailwind (utility styles).

**Why this stack**

- **MapLibre GL** is an open-source fork of Mapbox GL. Free, self-hostable, fully stylable. Drop-in replacement for Google Maps with much more design flexibility.
- **deck.gl** layers on top of MapLibre for high-performance WebGL rendering — arc flows, hex grids, animated particles. This is the library Uber and Carto use for their own products.
- **Zustand** over Redux — simpler, less boilerplate, good for the modest state size of this app (current layer, date, selected country, view mode).
- **urql** over Apollo — lighter, composable, sufficient for our needs.

**Module structure**

```
frontend/
├── src/
│   ├── app/                  # Routing, shell, top-level state
│   ├── map/                  # Map canvas + layer rendering
│   │   ├── renderers/        # Arc, choropleth, hex, particle
│   │   └── basemap/          # MapLibre setup + styles
│   ├── panels/               # Left rail, right country panel
│   ├── timeline/             # Scrubber + events
│   ├── layers/               # Layer registry (TS side)
│   ├── skins/                # Theme tokens, map styles per skin
│   └── api/                  # Generated GraphQL types + hooks
└── vite.config.ts
```

Static build output — can be hosted on any CDN or object store with HTTP access.

### 3.6 CMS (MDX in git)

Editorial content (country notes, event entries, layer introductions) lives as MDX files in a separate git repo. A build step transforms MDX → JSON and loads it into Postgres on deploy. This is Git-as-a-CMS — simple, versioned, reviewable via PRs, no third-party dependency.

If the editorial team grows and wants a WYSIWYG, graduate to Sanity or Contentful in v1.1.

---

## 4. Data model

Single Postgres database with extensions: **PostGIS** (geospatial), **TimescaleDB** (hypertables for time series), **pg_trgm** (text search on events). Schemas: `raw`, `staging`, `analytics`, `editorial`.

### Core tables (analytics schema)

```sql
-- Dimensions

CREATE TABLE entities (
  entity_id      TEXT PRIMARY KEY,     -- ISO-3166 alpha-3 for countries
  type           TEXT NOT NULL,        -- 'country', 'region', 'port', 'pipeline'
  display_name   TEXT NOT NULL,
  geometry       GEOMETRY(MULTIPOLYGON, 4326),
  metadata       JSONB
);

CREATE TABLE commodities (
  commodity_id   TEXT PRIMARY KEY,     -- 'crude_oil', 'electricity', 'gold'
  display_name   TEXT NOT NULL,
  unit_primary   TEXT NOT NULL,        -- 'mbd', 'TWh', 'tonnes'
  hs_codes       TEXT[],               -- for Comtrade joins
  metadata       JSONB
);

CREATE TABLE data_sources (
  source_id      TEXT PRIMARY KEY,
  display_name   TEXT NOT NULL,
  license        JSONB,
  cadence        INTERVAL,
  url            TEXT
);

-- Facts (hypertables)

CREATE TABLE observations (
  ts             TIMESTAMPTZ NOT NULL,
  entity_id      TEXT NOT NULL REFERENCES entities,
  commodity_id   TEXT REFERENCES commodities,
  metric         TEXT NOT NULL,        -- 'production', 'stocks', 'price'
  value          DOUBLE PRECISION NOT NULL,
  unit           TEXT NOT NULL,
  source_id      TEXT NOT NULL REFERENCES data_sources,
  ingested_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
SELECT create_hypertable('observations', 'ts');
CREATE INDEX ON observations (commodity_id, metric, ts DESC);
CREATE INDEX ON observations (entity_id, commodity_id, ts DESC);

CREATE TABLE flows (
  period_start   DATE NOT NULL,
  period_end     DATE NOT NULL,
  source_entity  TEXT NOT NULL REFERENCES entities,
  dest_entity    TEXT NOT NULL REFERENCES entities,
  commodity_id   TEXT NOT NULL REFERENCES commodities,
  volume         DOUBLE PRECISION NOT NULL,
  unit           TEXT NOT NULL,
  source_id      TEXT NOT NULL REFERENCES data_sources,
  ingested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (period_start, source_entity, dest_entity, commodity_id)
);
CREATE INDEX ON flows (commodity_id, period_start);
CREATE INDEX ON flows (source_entity, commodity_id, period_start);
CREATE INDEX ON flows (dest_entity, commodity_id, period_start);

-- Spatial index

CREATE TABLE hex_country_weights (
  hex_id         BIGINT NOT NULL,      -- H3 cell id
  entity_id      TEXT NOT NULL REFERENCES entities,
  weight         DOUBLE PRECISION NOT NULL,  -- 0.0–1.0 overlap fraction
  resolution     SMALLINT NOT NULL,
  PRIMARY KEY (hex_id, entity_id)
);

-- Editorial

CREATE TABLE events (
  event_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ts             TIMESTAMPTZ NOT NULL,
  headline       TEXT NOT NULL,
  body           TEXT NOT NULL,
  category       TEXT NOT NULL,        -- 'policy', 'disruption', 'price'
  severity       SMALLINT NOT NULL,    -- 1–5
  commodity_ids  TEXT[],
  entity_ids     TEXT[],
  sources        JSONB                 -- external links
);
CREATE INDEX ON events (ts);
CREATE INDEX ON events USING GIN (commodity_ids);

CREATE TABLE country_notes (
  entity_id      TEXT NOT NULL REFERENCES entities,
  commodity_id   TEXT NOT NULL REFERENCES commodities,
  as_of          DATE NOT NULL,
  body_mdx       TEXT NOT NULL,
  PRIMARY KEY (entity_id, commodity_id, as_of)
);
```

### Design notes

- **One wide `observations` table** over per-metric tables. Schema evolution (adding metrics) is data, not DDL.
- **`flows` is its own table** because queries against it are structurally different (bilateral lookups, top-N by dest).
- **Period-based flows** rather than point-in-time — trade data is naturally aggregated over months.
- **`metadata` JSONB** on entities and commodities is the escape hatch for future fields.
- **Time granularity** is flexible via TimescaleDB — we store at native resolution and downsample in query.

---

## 5. API contract (GraphQL sketch)

```graphql
type Query {
  layers: [Layer!]!
  layer(id: ID!): Layer

  worldState(layerId: ID!, date: Date!, view: ViewMode!): WorldState!
  country(entityId: ID!, layerId: ID!, date: Date!): CountryDetail!
  timeline(layerId: ID!, from: Date!, to: Date!): [TimelinePoint!]!
  events(layerId: ID, from: Date!, to: Date!): [Event!]!
}

type Layer {
  id: ID!
  displayName: String!
  commodity: Commodity!
  renderers: [RendererConfig!]!
  freshness: FreshnessInfo!
}

type WorldState {
  layerId: ID!
  date: Date!
  countryMetrics: [CountryMetric!]!   # choropleth data
  flows: [Flow!]!                     # arcs
  priceSignal: PriceSignal
}

type CountryDetail {
  entity: Entity!
  production: MetricSeries
  imports: [BilateralFlow!]!          # top N sources
  exports: [BilateralFlow!]!          # top N destinations
  trend: MetricSeries!
  notes: [CountryNote!]!
}

type Flow {
  source: Entity!
  dest: Entity!
  volume: Float!
  unit: String!
}

type Event {
  id: ID!
  ts: DateTime!
  headline: String!
  body: String!
  category: EventCategory!
  severity: Int!
  sources: [ExternalSource!]!
}

enum ViewMode { FLOWS STOCKS COMBINED }
```

Queries are shallow and composable — the frontend can fetch exactly what it needs per view.

---

## 6. Extensibility model

This is the key architectural commitment: new layers, data sources, renderers, and skins are *additions* not *modifications*.

### 6.1 Layers (resources)

Each layer is defined by a manifest:

```yaml
# layers/crude_oil.yaml
id: crude_oil
display_name: Crude Oil
commodity_id: crude_oil
color_ramp: amber                     # resolved by skin
renderers:
  - type: choropleth
    metric: production_kbd
    scale: log
  - type: arc
    source: flows
    weight_metric: volume_mbd
    min_width_px: 0.5
    max_width_px: 4.0
price_signal:
  metric: brent_spot_usd
  label: Brent
  format: currency_usd
data_sources:
  - eia_intl_petroleum
  - un_comtrade
  - eia_brent
freshness_sla:
  prices: 24h
  production: 7d
  trade: 45d
editorial:
  intro_mdx: layers/crude_oil/intro.mdx
```

Adding a new layer (LNG, copper, wheat) is:

1. Write the YAML manifest.
2. If the data source is new, add its adapter (Section 3.1).
3. If new metrics, add rows to the commodity dim.
4. Write editorial intro and country notes (MDX).
5. Deploy.

Zero changes to API code or frontend code, because both read the manifest and behave accordingly.

### 6.2 Data sources

Already covered in Section 3.1 — `DataSource` protocol, one class per source, registered in the adapter directory. Add a source without touching orchestration code.

### 6.3 Skins (visual themes)

A skin is a JSON bundle defining:

- Color tokens (background, text, ramps per commodity).
- MapLibre basemap style URL.
- Typography (font family, weights).
- Arc animation parameters (speed, particle density).
- Per-layer color ramp references.

```json
// skins/civ-dark.json
{
  "id": "civ-dark",
  "display_name": "Civ Dark",
  "tokens": {
    "bg_primary": "#0d1420",
    "text_primary": "#FAEEDA",
    "ramp_amber": ["#FAC775", "#EF9F27", "#BA7517"]
  },
  "basemap_style": "https://tiles.terraflux.com/styles/civ-dark.json",
  "arc_animation": { "speed": 1.2, "particle_density": 0.6 }
}
```

The frontend loads the active skin at runtime and applies tokens via CSS variables and deck.gl layer config.

### 6.4 Renderers

Each renderer type (`choropleth`, `arc`, `hex`, `particle`) is a standalone TS module implementing a common interface:

```ts
interface Renderer<Config> {
  id: string;
  buildLayer(data: LayerData, config: Config, skin: Skin): deck.gl.Layer;
}
```

Adding a new renderer (say, Sankey overlay for flow composition) is a new module registered in the renderer map. Layer manifests opt into renderers by name.

---

## 7. Deployment

### 7.1 Cloud-agnostic principles

Every component runs as a Docker container. Every external dependency has at least two providers behind an interface. Cloud-specific services are avoided in the critical path.

| Dependency | Cloud-agnostic choice | Example providers |
|---|---|---|
| Compute | Docker containers | Fly.io, Railway, Render, AWS ECS/EKS, GCP Cloud Run/GKE, Azure Container Apps/AKS, DigitalOcean App Platform |
| Postgres | Managed Postgres (vanilla + extensions) | Neon, Supabase, Aiven, AWS RDS, GCP CloudSQL, Azure Database, Crunchy Bridge |
| Object storage | S3 API-compatible | AWS S3, Cloudflare R2, GCS (with HMAC), Backblaze B2, MinIO (self-hosted) |
| Cache | Redis | Upstash, Redis Cloud, ElastiCache, Memorystore |
| CDN | Cloudflare (provider-agnostic) or any CDN | Cloudflare, Fastly, CloudFront |
| Secrets | SOPS + age, or cloud secret manager | SOPS-encrypted files in git, AWS Secrets Manager, GCP Secret Manager, HashiCorp Vault |
| DNS | Any | Cloudflare, Route 53, Namecheap |
| Observability | OpenTelemetry wire protocol | Grafana Cloud, Datadog, Honeycomb, self-hosted Grafana + Loki + Tempo |

**Rule of thumb:** if a provider's API is standard (S3 API, Postgres wire protocol, Redis protocol, OTLP), we use it. If it's proprietary (DynamoDB, Cloud Firestore, Cosmos DB), we don't.

### 7.2 Recommended v1 deployment (simplest path)

For a one-engineer team, the cheapest and fastest path:

- **Compute:** Fly.io for the Rust API and the Dagster scheduler (container-native, multi-region, good pricing).
- **Postgres:** Neon (serverless, branching, cheap; supports PostGIS and TimescaleDB).
- **Object store:** Cloudflare R2 (S3-compatible, no egress fees).
- **Cache:** Upstash Redis (serverless, pay-per-request).
- **CDN:** Cloudflare (free tier for frontend static hosting).
- **Secrets:** SOPS + age, encrypted in git; unsealed in CI.
- **Observability:** Grafana Cloud free tier, OpenTelemetry from services.

Monthly cost estimate for v1 (low traffic): **$50–$150**.

### 7.3 Scale-up path

When usage grows:

- **Compute:** Move to Kubernetes (EKS/GKE/AKS) or stay on Fly.io — both scale to well beyond v1 needs.
- **Postgres:** Graduate to a dedicated managed Postgres (Aiven, Crunchy) for larger instances.
- **Cache:** Dedicated Redis instance.
- **CDN:** No change needed; Cloudflare scales.

No architectural change; just bigger containers and dedicated DB instances.

### 7.4 IaC (Terraform)

All infrastructure is defined in Terraform using provider-specific modules behind a common interface. The same `terraform apply` works against any supported cloud with only `variables.tfvars` differences.

```
infra/
├── modules/
│   ├── compute/              # wraps cloud-specific runners
│   ├── postgres/             # wraps managed Postgres
│   ├── object_store/
│   └── cache/
├── environments/
│   ├── dev/
│   ├── staging/
│   └── prod/
└── providers/                # per-cloud glue
    ├── fly/
    ├── aws/
    └── gcp/
```

**Why Terraform over Pulumi/CDK:** broader multi-cloud provider support, more mature, more portable.

### 7.5 CI/CD

- **GitHub Actions** for CI (cloud-agnostic runner).
- On merge to `main`: build container images → push to ghcr.io or DockerHub → deploy to staging → run smoke tests → auto-deploy to production (or manual approval).
- **Database migrations** run as a pre-deploy step via `sqlx migrate` (Rust API) and `dbt run` (analytics).
- **Zero-downtime deploys** via rolling updates; the API is stateless and horizontally scalable.

### 7.6 Environments

- **dev** — local Docker Compose (Postgres + Redis + MinIO + Dagster + API + frontend dev server). One command to spin up.
- **staging** — full cloud deployment, separate DB, synthetic data or day-lagged prod copy.
- **prod** — separate VPC/project, production secrets.

Local dev is a priority — engineers should be able to reproduce the full system offline.

---

## 8. Observability

- **Logging:** Structured JSON logs from every service (`tracing` in Rust, `structlog` in Python). Shipped to Loki (or equivalent) via OpenTelemetry.
- **Metrics:** Prometheus-format metrics exposed from API and ingestion. Key SLIs: API p95 latency, ingestion job success rate, data freshness per source.
- **Traces:** OpenTelemetry spans across ingestion runs and API requests. Sampled in prod.
- **Alerts:** Page on (a) API 5xx rate >1%, (b) any source freshness SLA breach, (c) ingestion job failure, (d) DB connection pool exhaustion.
- **Data quality dashboards:** Great Expectations or Soda produces HTML reports on every dbt run; failures block deployment.
- **Freshness UI surface:** the frontend reads a `FreshnessInfo` object per layer and displays "data as of" prominently. Users see when something's stale.

---

## 9. Security

- **TLS everywhere** — CDN-terminated with HTTPS redirect.
- **Secrets management** — SOPS + age for repo-committed encrypted secrets; unsealed only in CI. Never in code, never in plaintext env vars committed to git.
- **Database access** — API uses a least-privileged role (read on analytics schema, write only on specific tables like cache). Ingestion uses a separate role.
- **Rate limiting** — Cloudflare rate rules for the API endpoint. Per-IP GraphQL query complexity limits to block runaway queries.
- **Auth (v1.1):** When accounts ship, use an OIDC provider (Auth0, Clerk, or self-hosted Keycloak). Sessions in secure HTTP-only cookies. Tokens never in localStorage.
- **Data licensing** — every row carries `source_id`; the API attaches license metadata to responses. If a source restricts raw redistribution, the API serves derived stats only.
- **Dependency scanning** — Dependabot + cargo-audit + pip-audit in CI.

---

## 10. Performance and scaling

**Targets (from product spec)**

- First meaningful paint ≤3s on mid-tier laptop over 20Mbps.
- Layer switch ≤500ms.
- Timeline scrub ≥30fps arc animation.
- API p95 ≤500ms for standard queries.

**How we hit them**

- Precompute aggregates in dbt (`country_daily_totals`, `top_partners_by_commodity_month`) so the API serves precomputed rows, not live joins.
- Cache hot queries in Redis (TTL matches data update cadence).
- Serve static frontend assets via CDN with long cache; data responses via CDN with short TTL (60–300s).
- deck.gl renders arcs and particles on the GPU; the frontend never iterates 10k features in JS.
- GraphQL persistent queries (whitelist in prod) to reduce parsing and enable query-level caching.

**Capacity estimate**

v1 dataset: ~50 countries × 10 metrics × 10 years × monthly = ~60k observation rows per layer. Well within a single-digit-GB Postgres instance. Cache hits carry nearly all read traffic.

---

## 11. Evolution path to v2

v2 themes: **scenarios** (what-ifs), **user accounts**, **more layers**, **intraday data**, **embeds**.

The architecture supports each without rewrite:

- **Scenarios** — the `engine/` module in the Rust API grows from a turn-advancer into a simulation runner. Compiled to WASM, it also runs in-browser for interactive what-ifs. New GraphQL types (`Scenario`, `ScenarioResult`) added without touching existing ones.
- **User accounts** — an `auth/` module bolts on. New tables (`users`, `saved_views`, `alerts`) live in their own schema.
- **More layers** — already designed as manifest-driven. Each new layer is additive.
- **Intraday data** — TimescaleDB handles sub-daily granularity natively. Adding a real-time source means a new adapter with a shorter cadence; everything downstream adapts via the query layer.
- **Embeds** — the SPA already encodes state in URL; iframe embed is a thin wrapper + a postMessage protocol.

---

## 12. Risks and open questions

**Technical risks**

- **MapLibre basemap styling investment.** Building a custom Civ-aesthetic style is non-trivial. Allocate design time; consider starting with an off-the-shelf dark style and customizing.
- **Comtrade API rate limits.** Backoff, caching, and staged fetching required; plan 1–2 days of ingestion engineering per source.
- **Data quality edge cases** (negative values in trade data, country code changes like South Sudan in 2011). Build a validation layer early.
- **TimescaleDB vs stock Postgres.** If managed Postgres provider doesn't support TimescaleDB (Neon does; some don't), we fall back to native Postgres partitioning. Design the query layer to work either way.

**Operational risks**

- **Single-region v1** means a regional outage takes the app down. Acceptable for v1; plan multi-region for v2.
- **Schema evolution** on `observations` and `flows` — use additive migrations; never delete columns in a single deploy.

**Open questions**

- **H3 resolution default** — res 3 for global view, res 4 for regional? Benchmark rendering performance before committing.
- **When do we introduce a separate analytics DB?** If Postgres-as-everything starts to hurt, DuckDB-in-front or a managed ClickHouse could offload. Defer until we see evidence of it.
- **LLM integration for v2 news generation** — which provider, what's the cost model, is there a fallback? Park for v2 design doc.
- **i18n strategy** — English only in v1, but content fields (country notes, events) should have a `locale` column from day one so migration to multi-locale is cheap.

---

## 13. Appendix — local dev quick-start (target)

```bash
# Prerequisites: Docker, Rust, Node 20+, Python 3.11+, uv

git clone https://github.com/terraflux/terraflux
cd terraflux
make dev-up                     # starts Postgres + Redis + MinIO + Dagster
make ingest-sample              # pulls last 90 days of EIA + Comtrade into local DB
make api                        # runs Rust API at :8080
make frontend                   # runs Vite dev server at :5173
```

One command to a working local environment is a hard requirement — it's what makes the system approachable for new contributors.

---

*End of spec.*
