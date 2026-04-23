"""EIA Brent spot price adapter.

Series: RBRTE (Europe Brent Spot Price FOB, USD/barrel).
Endpoint: https://api.eia.gov/v2/petroleum/pri/spt/data/
Cadence: monthly (daily also available but MVP uses monthly to match storage).
Auth:   `api_key` query parameter (required — register at eia.gov/opendata).
"""
from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from .base import FetchResult, Observation, monthly_iso_to_date


EIA_V2 = "https://api.eia.gov/v2"


class EiaBrent:
    id = "eia_brent"
    version = "v2"

    def __init__(self, api_key: str, client: httpx.Client | None = None):
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=30.0)

    def fetch(self, since: date | None = None) -> FetchResult:
        start = since.strftime("%Y-%m") if since else "2015-01"
        rows = self._fetch_all(start)
        observations = [self._row_to_obs(r) for r in rows if r.get("value") is not None]
        return FetchResult(observations=observations)

    # ---- internals -------------------------------------------------------

    def _fetch_all(self, start: str) -> list[dict[str, Any]]:
        """Paginate through the monthly series. EIA v2 returns `total` and
        accepts `offset`+`length` (max 5000 per request)."""
        url = f"{EIA_V2}/petroleum/pri/spt/data/"
        out: list[dict[str, Any]] = []
        offset = 0
        page = 5000
        while True:
            resp = self.client.get(
                url,
                params={
                    "api_key": self.api_key,
                    "frequency": "monthly",
                    "data[0]": "value",
                    "facets[series][]": "RBRTE",
                    "start": start,
                    "sort[0][column]": "period",
                    "sort[0][direction]": "asc",
                    "offset": offset,
                    "length": page,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
            data = payload.get("response", {}).get("data", [])
            if not data:
                break
            out.extend(data)
            total = int(payload.get("response", {}).get("total", len(out)))
            offset += len(data)
            if offset >= total:
                break
        return out

    def _row_to_obs(self, row: dict[str, Any]) -> Observation:
        return Observation(
            ts=monthly_iso_to_date(row["period"]),
            entity_id="WORLD",
            commodity_id="crude_oil",
            metric="price_brent",
            value=float(row["value"]),
            unit="USD/bbl",
            source_id=self.id,
        )
