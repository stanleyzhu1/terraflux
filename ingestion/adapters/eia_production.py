"""EIA International crude oil production by country.

Endpoint: https://api.eia.gov/v2/international/data/
Filters:
  activityId=1   (Production)
  productId=55   (Crude oil, NGPL, and other liquids)
  unit=TBPD      (thousand barrels per day)
  frequency=monthly
Returns country-level monthly production for all reporters.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import httpx

from .base import FetchResult, Observation, monthly_iso_to_date

EIA_V2 = "https://api.eia.gov/v2"

# Subset of country codes aligned with the MVP frontend's country list.
# EIA uses ISO-3 alpha where possible; countryRegionTypeId='c' marks a country
# row as opposed to a region aggregate.
DEFAULT_COUNTRIES: tuple[str, ...] = (
    "USA", "SAU", "RUS", "CAN", "IRQ", "CHN", "IRN", "ARE", "KWT", "BRA",
    "NOR", "MEX", "KAZ", "NGA", "QAT", "DZA", "AGO", "GBR", "COL", "OMN",
    "LBY", "VEN", "IND", "IDN", "ECU", "JPN", "KOR", "DEU", "ITA", "ESP",
    "NLD", "FRA", "SGP", "TUR", "THA",
)


class EiaProduction:
    id = "eia_intl_petroleum"
    version = "v2"

    def __init__(
        self,
        api_key: str,
        countries: Iterable[str] = DEFAULT_COUNTRIES,
        client: httpx.Client | None = None,
    ):
        self.api_key = api_key
        self.countries = tuple(countries)
        self.client = client or httpx.Client(timeout=60.0)

    def fetch(self, since: date | None = None) -> FetchResult:
        start = since.strftime("%Y-%m") if since else "2015-01"
        rows = self._fetch_all(start)
        observations: list[Observation] = []
        for row in rows:
            # Skip region aggregates (OECD, non-OECD, world) — we only want country rows.
            if row.get("countryRegionTypeId") != "c":
                continue
            val = row.get("value")
            if val in (None, "", "NA"):
                continue
            try:
                value = float(val)
            except ValueError:
                continue
            observations.append(Observation(
                ts=monthly_iso_to_date(row["period"]),
                entity_id=row["countryRegionId"],
                commodity_id="crude_oil",
                metric="production_kbd",
                value=value,
                unit="kbd",
                source_id=self.id,
            ))
        return FetchResult(observations=observations)

    # ---- internals -------------------------------------------------------

    def _fetch_all(self, start: str) -> list[dict[str, Any]]:
        """Paginate the international endpoint. We request one country at a
        time to keep payloads manageable and stay well under EIA's 5000-row
        per-request cap. Per-country monthly rows ~130 back to 2015, so one
        page per country is plenty."""
        url = f"{EIA_V2}/international/data/"
        out: list[dict[str, Any]] = []
        for cc in self.countries:
            offset = 0
            while True:
                resp = self.client.get(
                    url,
                    params=[
                        ("api_key", self.api_key),
                        ("frequency", "monthly"),
                        ("data[0]", "value"),
                        ("facets[activityId][]", "1"),
                        ("facets[productId][]", "55"),
                        ("facets[unit][]", "TBPD"),
                        ("facets[countryRegionId][]", cc),
                        ("start", start),
                        ("sort[0][column]", "period"),
                        ("sort[0][direction]", "asc"),
                        ("offset", str(offset)),
                        ("length", "5000"),
                    ],
                )
                resp.raise_for_status()
                payload = resp.json()
                data = payload.get("response", {}).get("data", [])
                if not data:
                    break
                out.extend(data)
                total = int(payload.get("response", {}).get("total", len(data)))
                offset += len(data)
                if offset >= total:
                    break
        return out
