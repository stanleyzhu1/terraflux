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

- No Rust API, no Postgres/PostGIS/TimescaleDB, no Dagster ingestion, no dbt, no Redis, no editorial CMS, no events service.
- **Data is synthetic but directionally plausible.** Production, flow, and price series come from `data/build_oil_data.py`, which models ~2019 EIA/Comtrade baselines with drift curves for the real post-2015 story (US shale boom, Venezuela collapse, Iran sanctions, Russia → EU decline in 2022, Brent price moves). Every number is fabricated; only the shape of the data is realistic. The UI flags this with a badge.
- Only the **crude oil** layer is wired end-to-end. Electricity and gold show in the rail but are marked "Soon" and gated — this matches the layer-manifest extensibility pattern from the design spec (§6.1), so adding them later is additive.
- No scenario engine, H3 hex view, skins, accounts, or embeds.

## Stack

- Vite + React 18 + TypeScript.
- MapLibre GL + deck.gl (`GeoJsonLayer` choropleth + `ArcLayer` flows).
- Zustand for state. URL sync via `history.replaceState`.
- Country polygons from `world-atlas` (110m TopoJSON, converted to GeoJSON at load).
- Vitest for pure-logic unit tests.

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

Dataset regeneration (uv-managed; the script is stdlib-only):

```
uv sync
uv run python data/build_oil_data.py
```

### Containerized (Docker)

```
docker compose up --build             # frontend at http://localhost:8080
docker compose --profile build run data  # regenerate crude_oil.json in-place
```

The `data` service is opt-in via compose profile so the usual `up` doesn't re-run the generator. The data service mounts `./frontend/public/data` into the container, so regeneration writes straight to the source tree and the next `up --build` picks up the new JSON.

## Verified vs. not verified

- **Verified:** type check, production build, 15 passing unit tests (URL ↔ state round-trip; `worldState` / `countryDetail` / date helpers; dataset shape and directional correctness like "Brent < \$25 in 2020-04", "Russia → Germany flow collapses > 90% by 2024"), dev server responds 200 on `/`, `/src/main.tsx`, and `/data/crude_oil.json`.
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
├── data/
│   └── build_oil_data.py           # dataset generator (directionally real)
└── frontend/
    ├── public/data/crude_oil.json  # generated, committed
    ├── src/
    │   ├── app/       # App shell, store, URL sync, top bar
    │   ├── data/      # types, loader, queries, iso3166 bridge
    │   ├── layers/    # layer registry (mirror of design-spec manifest)
    │   ├── map/       # deck.gl canvas
    │   ├── panels/    # LeftRail, CountryPanel, Sparkline
    │   ├── timeline/  # Timeline scrubber
    │   └── test/      # vitest
    ├── index.html
    ├── package.json
    ├── tsconfig.json
    └── vite.config.ts
```

## Path to the real architecture

The frontend was shaped to plug into the eventual Rust + GraphQL API described in the system design spec:

- `src/data/queries.ts` mirrors the GraphQL query shape (`worldState`, `countryDetail`, `timeline`). When the API ships, these become thin GraphQL wrappers; components don't change.
- `src/layers/registry.ts` mirrors the YAML layer manifest (§6.1). New layers are registry entries + a data URL.
- `src/data/loader.ts` is the only module that knows "data comes from a static JSON." Swap it for `urql`/`apollo` and the rest of the app is untouched.

Next concrete steps toward the full system would be: (1) stand up Postgres + schema from design-spec §4, (2) write the first Python ingestion adapter for EIA, (3) port `queries.ts` logic into Rust resolvers.
