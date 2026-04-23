"""CLI entry point.

Usage:
    uv run python -m ingestion.cli run --source eia_brent
    uv run python -m ingestion.cli run --source eia_production
    uv run python -m ingestion.cli run --source comtrade       # needs COMTRADE_API_KEY
    uv run python -m ingestion.cli seed-synthetic               # load synthetic JSON
    uv run python -m ingestion.cli bootstrap                    # init schema + seed dims
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .adapters.base import Flow, Observation, dedupe_observations, monthly_iso_to_date, period_end_of_month
from .adapters.comtrade import Comtrade
from .adapters.eia_brent import EiaBrent
from .adapters.eia_production import EiaProduction
from .config import default_db_path, load_env, project_root, required
from .storage import db as storage


def cmd_bootstrap(args: argparse.Namespace) -> int:
    db_path = Path(args.db) if args.db else default_db_path()
    with storage.connect(db_path) as conn, storage.transaction(conn):
        storage.init_schema(conn)
        storage.upsert_commodity(conn, "crude_oil", "Crude Oil", "kbd", hs_codes="2709")
        storage.upsert_data_source(conn, "eia_brent", "EIA Brent Spot (RBRTE)",
                                   "https://www.eia.gov/opendata/")
        storage.upsert_data_source(conn, "eia_intl_petroleum", "EIA International Petroleum",
                                   "https://www.eia.gov/opendata/")
        storage.upsert_data_source(conn, "un_comtrade", "UN Comtrade Plus",
                                   "https://comtradeplus.un.org/")
        storage.upsert_data_source(conn, "terraflux_synthetic",
                                   "TerraFlux synthetic (MVP seed)", "")
        storage.upsert_entity(conn, "WORLD", "aggregate", "World")
        print(f"initialized schema at {db_path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    db_path = Path(args.db) if args.db else default_db_path()
    since: date | None = None
    if args.since:
        since = monthly_iso_to_date(args.since)

    obs: list[Observation] = []
    flows: list[Flow] = []
    if args.source == "eia_brent":
        key = required("EIA_API_KEY", hint="get one at https://www.eia.gov/opendata/register.php")
        result = EiaBrent(api_key=key).fetch(since=since)
        obs = dedupe_observations(result.observations)
        print(f"eia_brent: fetched {len(obs)} observations")
    elif args.source == "eia_production":
        key = required("EIA_API_KEY", hint="get one at https://www.eia.gov/opendata/register.php")
        result = EiaProduction(api_key=key).fetch(since=since)
        obs = dedupe_observations(result.observations)
        countries = {o.entity_id for o in obs}
        print(f"eia_production: fetched {len(obs)} observations across {len(countries)} countries")
    elif args.source == "comtrade":
        result = Comtrade().fetch(since=since)
        flows = result.flows
        print(f"comtrade: fetched {len(flows)} flow rows")
    else:
        print(f"unknown source: {args.source}", file=sys.stderr)
        return 2

    with storage.connect(db_path) as conn, storage.transaction(conn):
        # Ensure country entities exist for any observations referencing them.
        for iso3 in {o.entity_id for o in obs} | {f.source_entity for f in flows} | {f.dest_entity for f in flows}:
            if iso3 == "WORLD":
                continue
            storage.upsert_entity(conn, iso3, "country", iso3)
        n_obs = storage.upsert_observations(conn, obs)
        n_flows = storage.upsert_flows(conn, flows)
        print(f"upserted {n_obs} observations, {n_flows} flows into {db_path}")
    return 0


def cmd_seed_synthetic(args: argparse.Namespace) -> int:
    """Load the bundled synthetic dataset into SQLite. This gives the Rust
    API a full dataset to serve immediately, for the parts of the pipeline
    (country-pair flows) that don't have a free live source yet."""
    db_path = Path(args.db) if args.db else default_db_path()
    json_path = project_root() / "frontend" / "public" / "data" / "crude_oil.json"
    payload = json.loads(json_path.read_text())

    with storage.connect(db_path) as conn, storage.transaction(conn):
        storage.init_schema(conn)
        storage.upsert_commodity(conn, "crude_oil", "Crude Oil", "kbd", hs_codes="2709")
        storage.upsert_data_source(conn, "terraflux_synthetic",
                                   "TerraFlux synthetic (MVP seed)", "")
        storage.upsert_entity(conn, "WORLD", "aggregate", "World")

        for c in payload["countries"]:
            storage.upsert_entity(conn, c["iso3"], "country",
                                  c["name"], c["lat"], c["lon"])

        n_prod = 0
        if not args.skip_production:
            obs = [
                Observation(
                    ts=monthly_iso_to_date(r["date"]),
                    entity_id=r["iso3"],
                    commodity_id="crude_oil",
                    metric="production_kbd",
                    value=r["value"],
                    unit="kbd",
                    source_id="terraflux_synthetic",
                )
                for r in payload["production"]
            ]
            n_prod = storage.upsert_observations(conn, obs)

        n_price = 0
        if not args.skip_price:
            price = [
                Observation(
                    ts=monthly_iso_to_date(r["date"]),
                    entity_id="WORLD",
                    commodity_id="crude_oil",
                    metric="price_brent",
                    value=r["value"],
                    unit="USD/bbl",
                    source_id="terraflux_synthetic",
                )
                for r in payload["price"]
            ]
            n_price = storage.upsert_observations(conn, price)

        flows = [
            Flow(
                period_start=monthly_iso_to_date(r["date"]),
                period_end=period_end_of_month(monthly_iso_to_date(r["date"])),
                source_entity=r["from"],
                dest_entity=r["to"],
                commodity_id="crude_oil",
                volume=r["value"],
                unit="kbd",
                source_id="terraflux_synthetic",
            )
            for r in payload["flows"]
        ]
        n_flows = storage.upsert_flows(conn, flows)
        print(f"seeded {len(payload['countries'])} entities, "
              f"{n_prod} production rows (synthetic), "
              f"{n_price} price rows (synthetic), "
              f"{n_flows} flow rows into {db_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    load_env()
    parser = argparse.ArgumentParser(prog="terraflux-ingest")
    parser.add_argument("--db", help="SQLite path (default: backend/data/terraflux.sqlite)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_boot = sub.add_parser("bootstrap", help="initialize schema + dimension rows")
    p_boot.set_defaults(func=cmd_bootstrap)

    p_run = sub.add_parser("run", help="fetch a source and upsert")
    p_run.add_argument("--source", required=True,
                       choices=["eia_brent", "eia_production", "comtrade"])
    p_run.add_argument("--since", help="YYYY-MM lower bound")
    p_run.set_defaults(func=cmd_run)

    p_seed = sub.add_parser("seed-synthetic", help="load the bundled synthetic dataset")
    p_seed.add_argument("--skip-production", action="store_true")
    p_seed.add_argument("--skip-price", action="store_true")
    p_seed.set_defaults(func=cmd_seed_synthetic)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
