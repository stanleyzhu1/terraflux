"""Unit tests for ingestion adapters. Uses respx to mock EIA / Comtrade HTTP
so tests run offline. A separate test marked `live` hits EIA for real when
EIA_API_KEY is present."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from pathlib import Path

import httpx
import pytest
import respx

from ingestion.adapters.base import monthly_iso_to_date
from ingestion.adapters.comtrade import Comtrade
from ingestion.adapters.eia_brent import EiaBrent
from ingestion.adapters.eia_production import EiaProduction
from ingestion.storage import db as storage


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


# ---------------------------------------------------------------------------
# EIA Brent — fixture-driven
# ---------------------------------------------------------------------------

@respx.mock
def test_eia_brent_parses_and_pages():
    respx.get("https://api.eia.gov/v2/petroleum/pri/spt/data/").mock(
        return_value=httpx.Response(200, json=_load("eia_brent_page.json")),
    )
    result = EiaBrent(api_key="fake").fetch(since=date(2015, 1, 1))
    assert len(result.observations) == 3
    prices = {o.ts: o.value for o in result.observations}
    assert prices[date(2020, 4, 1)] == 18.38
    assert prices[date(2022, 3, 1)] == 117.25
    for o in result.observations:
        assert o.commodity_id == "crude_oil"
        assert o.metric == "price_brent"
        assert o.unit == "USD/bbl"
        assert o.entity_id == "WORLD"
        assert o.source_id == "eia_brent"


@respx.mock
def test_eia_brent_paginates_when_total_exceeds_page():
    # Simulate a two-page response totalling 5003 rows, with distinct month
    # periods. Month index i → year 2015 + i//12, month 1 + i%12.
    def gen_rows(offset: int, n: int) -> list[dict]:
        rows = []
        for i in range(offset, offset + n):
            y = 2015 + i // 12
            m = 1 + i % 12
            rows.append({"period": f"{y}-{m:02d}", "series": "RBRTE",
                         "value": "50.0", "units": "$/BBL"})
        return rows

    calls = {"n": 0}
    def handler(_request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json={"response": {"total": "5003", "data": gen_rows(0, 5000)}})
        return httpx.Response(200, json={"response": {"total": "5003", "data": gen_rows(5000, 3)}})

    respx.get("https://api.eia.gov/v2/petroleum/pri/spt/data/").mock(side_effect=handler)
    result = EiaBrent(api_key="fake").fetch()
    assert len(result.observations) == 5003
    assert calls["n"] == 2


# ---------------------------------------------------------------------------
# EIA production — fixture-driven
# ---------------------------------------------------------------------------

@respx.mock
def test_eia_production_skips_non_country_rows_and_missing_values():
    # One country request returns a mix of country, region, and missing-value rows.
    sample = {
        "response": {
            "total": "4",
            "data": [
                {"period": "2020-01", "countryRegionId": "SAU", "countryRegionTypeId": "c", "value": "12000", "unit": "TBPD"},
                {"period": "2020-01", "countryRegionId": "OECD", "countryRegionTypeId": "r", "value": "30000", "unit": "TBPD"},
                {"period": "2020-02", "countryRegionId": "SAU", "countryRegionTypeId": "c", "value": None,     "unit": "TBPD"},
                {"period": "2020-03", "countryRegionId": "SAU", "countryRegionTypeId": "c", "value": "11900", "unit": "TBPD"},
            ]
        }
    }
    respx.get("https://api.eia.gov/v2/international/data/").mock(
        return_value=httpx.Response(200, json=sample),
    )
    result = EiaProduction(api_key="fake", countries=["SAU"]).fetch()
    assert len(result.observations) == 2
    assert all(o.entity_id == "SAU" for o in result.observations)
    assert sum(1 for o in result.observations if o.value == 12000) == 1


# ---------------------------------------------------------------------------
# Comtrade — gating on missing key
# ---------------------------------------------------------------------------

def test_comtrade_without_key_raises(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="subscription key"):
        Comtrade(api_key=None).fetch()


# ---------------------------------------------------------------------------
# Storage round-trip — upsert twice, verify deduplication
# ---------------------------------------------------------------------------

def test_upsert_observation_is_idempotent(tmp_path):
    db_path = tmp_path / "t.sqlite"
    with storage.connect(db_path) as conn, storage.transaction(conn):
        storage.init_schema(conn)
        storage.upsert_commodity(conn, "crude_oil", "Crude Oil", "kbd")
        storage.upsert_data_source(conn, "test", "Test Source")
        storage.upsert_entity(conn, "SAU", "country", "Saudi Arabia")

    from ingestion.adapters.base import Observation
    obs = [
        Observation(monthly_iso_to_date("2020-01"), "SAU", "crude_oil",
                    "production_kbd", 12000.0, "kbd", "test"),
    ]
    with storage.connect(db_path) as conn, storage.transaction(conn):
        storage.upsert_observations(conn, obs)
    # Upsert again with a changed value.
    obs2 = [
        Observation(monthly_iso_to_date("2020-01"), "SAU", "crude_oil",
                    "production_kbd", 12500.0, "kbd", "test"),
    ]
    with storage.connect(db_path) as conn, storage.transaction(conn):
        storage.upsert_observations(conn, obs2)

    # Still one row; value updated.
    with sqlite3.connect(db_path) as c:
        rows = c.execute("SELECT value FROM observations").fetchall()
    assert len(rows) == 1
    assert rows[0][0] == 12500.0


# ---------------------------------------------------------------------------
# Live EIA — only runs when EIA_API_KEY is set
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not os.environ.get("EIA_API_KEY"), reason="needs live EIA_API_KEY")
def test_live_eia_brent_returns_recent_data():
    key = os.environ["EIA_API_KEY"]
    result = EiaBrent(api_key=key).fetch(since=date(2024, 1, 1))
    assert len(result.observations) >= 12, "should have a year+ of monthly Brent rows"
    latest = max(result.observations, key=lambda o: o.ts)
    assert 30 <= latest.value <= 200, f"sanity: latest Brent price should be 30-200 USD/bbl, got {latest.value}"
