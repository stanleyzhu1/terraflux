# TerraFlux — MVP

Interactive atlas of global resource flows. See [`terraflux-v1-product-spec.md`](terraflux-v1-product-spec.md) for scope and [`terraflux-v1-system-design.md`](terraflux-v1-system-design.md) for the target architecture.

## What this MVP is

A frontend-only slice of the product that demonstrates the three core journeys from the spec (§5):

- **Global exploration** — world map with animated arc flows, dark "Civ" aesthetic, layer rail.
- **Country drill-down** — click any country for production, top 5 import/export partners, 2015–present trend, net-export flag.
- **Historical replay** — monthly timeline scrubber, play/pause, captures events like the 2020 oil price crash and the 2022 Russia → EU flow collapse.
- **Shareable URLs** — `layer`, `date`, `country` encoded in query params; copy a URL and the recipient sees the same view.

## What this MVP is not

Every deferred piece from the system design is still deferred:

- No Postgres/PostGIS/TimescaleDB, no Dagster, no dbt, no Redis, no editorial CMS, no events service, no scenario engine, no H3 hex view, no skins, no accounts.
- Only the **crude oil** layer is wired end-to-end. Electricity and gold show in the rail but are marked "Soon" and gated — this matches the layer-manifest extensibility pattern from the design spec (§6.1), so adding them later is additive.
- **Flows are still synthetic.** Production and Brent price are live EIA; bilateral trade requires a Comtrade Plus subscription that the MVP doesn't have, so the SQLite `flows` table is seeded from the bundled synthetic dataset (directionally plausible, clearly flagged in UI).

## Stack

**Frontend**
- Vite + React 18 + TypeScript.
- MapLibre GL + deck.gl (`GeoJsonLayer` choropleth + `ArcLayer` flows).
- Zustand for state. URL sync via `history.replaceState`.
- Country polygons from `world-atlas` (110m TopoJSON, converted to GeoJSON at load).
- Vitest for pure-logic unit tests.

**Backend**
- **Ingestion** — Python 3.11+, uv-managed, `httpx` for HTTP, `respx` for test mocking, stdlib `sqlite3` for storage. Single-package `ingestion/` with a `DataSource` protocol mirroring system-design §3.1. Three adapters: EIA Brent (live), EIA international production (live), UN Comtrade (gated on `COMTRADE_API_KEY`).
- **API** — Rust 2021 edition, Axum 0.8 + async-graphql 7 + SQLx 0.8 (SQLite) + Tokio. Hexagonal layout (`domain` / `repository` / `graphql`) per system-design §3.2.
- **Storage** — SQLite for MVP (60k observations fits comfortably). Schema in `ingestion/storage/schema.sql` is a SQLite translation of system-design §4; switching to Postgres is a dialect pass on the DDL and a connection-string change.

## Run

### Local (native)

Frontend:

```
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # production bundle
npm run typecheck  # tsc -b --noEmit
npm test           # vitest run
```

Backend — ingestion (requires `EIA_API_KEY` in `.env.local`):

```
uv sync
uv run python -m ingestion.cli bootstrap                # init SQLite schema
uv run python -m ingestion.cli run --source eia_brent   # live Brent price (~130 rows)
uv run python -m ingestion.cli run --source eia_production  # live production by country
uv run python -m ingestion.cli seed-synthetic \
    --skip-production --skip-price                      # bilateral flows from bundled JSON
uv run pytest tests/                                    # unit tests (offline, fixtures)
```

Backend — Rust API:

```
cd backend
cargo test                           # unit + integration tests
cargo run                            # serves http://localhost:8081
# GraphiQL UI: open http://localhost:8081/graphiql
```

Frontend pointed at the live API:

```
# In one terminal:
cd backend && cargo run
# In another:
cd frontend
VITE_API_URL=http://localhost:8081 npm run dev   # http://localhost:5173
```

When `VITE_API_URL` is set, `src/data/loader.ts` issues a `layerBundle` GraphQL query against the Rust API; otherwise it falls back to `/data/crude_oil.json`. The UX is identical either way — only the data source changes.

Synthetic dataset regeneration (used for seeding flows):

```
uv run python data/build_oil_data.py
```

### Containerized (Docker)

```
docker compose up --build             # frontend at http://localhost:8080
docker compose --profile build run data  # regenerate crude_oil.json in-place
```

The `data` service is opt-in via compose profile so the usual `up` doesn't re-run the generator. The data service mounts `./frontend/public/data` into the container, so regeneration writes straight to the source tree and the next `up --build` picks up the new JSON.

## Verified vs. not verified

- **Verified frontend:** type check, production build, 15 passing Vitest tests (URL ↔ state round-trip; `worldState` / `countryDetail` / date helpers; dataset shape and directional correctness like "Brent < \$25 in 2020-04", "Russia → Germany flow collapses > 90% by 2024"), dev server responds 200 on `/`, `/src/main.tsx`, and `/data/crude_oil.json`.
- **Verified backend:**
  - 5 Python unit tests (adapter parsing, pagination, Comtrade gating, upsert idempotency) — `uv run pytest tests/`.
  - 6 Rust integration tests (layers, worldState, country ranking, bounds, null-for-unknown, layerBundle) — `cargo test`.
  - Live EIA fetch produced 135 Brent rows (Mar 2022 = \$117.25 ✓) and 4,620 production rows across 35 countries.
  - Running Rust API serves real GraphQL: `worldState(2022-03-01)` returns 35 country metrics + 88 flows + real Brent; `country(RUS, 2022-03-01)` correctly ranks CHN > TUR > DEU > ITA > NLD with EIA-sourced Russia production ~11,260 kb/d.
  - Production caveat: EIA product 55 is "Crude oil, NGPL, and other liquids" so "production" is total-liquids, not crude-only. Fix is to switch to `productId=53` in a follow-up if strict crude is needed.
- **Verified frontend ↔ API wire:** 4 loader vitest tests cover static-JSON fallback, GraphQL path with env injection, trailing-slash handling, and error surfacing. Production build with `VITE_API_URL=http://localhost:8081` bakes the URL into the bundle (grep-confirmed) and serves 200 on both `/` and the main JS asset. `layerBundle` resolver end-to-end returns 35 countries + 4,620 production rows + 12,016 flow rows + 135 price rows.
- **Not verified without a browser:** visual rendering, arc animation, click-to-drill, timeline scrub. Quick manual check list:
  1. Map loads — countries filled amber-graded by production, arcs visible.
  2. Click Germany — right panel shows top import sources; click Russia in that list → map re-focuses on Russia.
  3. Drag scrubber to `2022-03` — Brent badge jumps to \$117; Russia → EU arcs still fat. Drag to `2023-06` — those arcs are gone and Russia → India / China are thick.
  4. Press Play — timeline auto-advances. Pause.
  5. Copy the URL (should have `?date=…&country=…`), open a new tab, paste → same view.

## File layout

```
terraflux/
├── CLAUDE.md
├── terraflux-v1-product-spec.md
├── terraflux-v1-system-design.md
├── pyproject.toml                 # uv-managed Python project
├── docker-compose.yml
├── data/
│   └── build_oil_data.py          # synthetic dataset generator
├── ingestion/                     # Python adapters + SQLite storage
│   ├── adapters/                  # eia_brent, eia_production, comtrade, base
│   ├── storage/                   # schema.sql + db helpers
│   └── cli.py                     # `python -m ingestion.cli ...`
├── backend/                       # Rust API
│   ├── Cargo.toml
│   ├── data/terraflux.sqlite      # gitignored — produced by ingestion
│   ├── src/
│   │   ├── main.rs                # Axum bootstrap + GraphiQL
│   │   ├── config.rs
│   │   ├── domain/                # pure types (Entity, Observation, Flow, …)
│   │   ├── graphql/               # async-graphql schema + resolvers
│   │   └── repository/            # SqliteRepo (all SQLx queries)
│   └── tests/graphql_integration.rs
├── frontend/                      # React + deck.gl SPA (static JSON for now)
│   ├── public/data/crude_oil.json
│   └── src/{app, data, layers, map, panels, timeline, test}/
└── tests/                         # Python adapter tests
```

## Path to the real architecture

Most of the system-design spec is now in place (ingestion adapters, Rust+GraphQL API, hexagonal layout, frontend wired to the API). What's left on the way to v1:

1. **Real bilateral flows.** Provision a UN Comtrade Plus subscription (or implement an Eurostat / US Census fallback). Adapter already in place: `ingestion/adapters/comtrade.py`.
2. **Migrate SQLite → Postgres + PostGIS + TimescaleDB.** Translate `ingestion/storage/schema.sql` (hypertable for `observations`, GEOMETRY column on `entities`). Update `backend/src/repository/mod.rs` queries — most are vanilla SQL and port directly.
3. **Deploy.** Fly.io for the Rust API + Cloudflare Pages for the frontend is the fastest path. One GitHub Actions workflow per service.
4. **Scheduler.** Wrap the Python CLI as Dagster assets (`eia_brent` is already an asset-sized unit) and set up daily cron.
5. **Caching + CDN.** Wrap hot GraphQL queries with Redis (keyed by `layer + date + view`). The frontend already does a single bulk fetch per layer load, so CDN-edge caching that single query gets you most of the way.
6. **Editorial CMS.** MDX-in-git → build step → `events` / `country_notes` tables.
7. **Additional layers.** Electricity (EIA-930 + ENTSO-E) and Gold (IMF IFS + LBMA) drop in via the existing manifest pattern (`src/layers/registry.ts` on the frontend, `domain::layers_registry` on the backend).
