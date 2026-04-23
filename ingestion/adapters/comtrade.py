"""UN Comtrade crude oil bilateral flows (HS 2709).

Endpoint: https://comtradeapi.un.org/data/v1/get/C/A/HS
Auth: subscription key in 'Ocp-Apim-Subscription-Key' header.

The Comtrade Plus tier requires registration at comtradeplus.un.org. The
free public preview endpoint returns empty payloads. When the env var
COMTRADE_API_KEY is unset, calling fetch() raises RuntimeError so the caller
can fall back to synthetic data.
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any, Iterable

import httpx

from .base import Flow, FetchResult, period_end_of_month, monthly_iso_to_date


COMTRADE_V1 = "https://comtradeapi.un.org/data/v1/get"

# Map Comtrade numeric reporter/partner IDs ↔ ISO-3 alpha for the countries
# we care about. Intentionally narrow — only the MVP country list.
# Numeric codes follow UN M49.
ISO3_TO_M49: dict[str, int] = {
    "USA": 842, "SAU": 682, "RUS": 643, "CAN": 124, "IRQ": 368, "CHN": 156,
    "IRN": 364, "ARE": 784, "KWT": 414, "BRA": 76,  "NOR": 578, "MEX": 484,
    "KAZ": 398, "NGA": 566, "QAT": 634, "DZA": 12,  "AGO": 24,  "GBR": 826,
    "COL": 170, "OMN": 512, "LBY": 434, "VEN": 862, "IND": 356, "IDN": 360,
    "ECU": 218, "JPN": 392, "KOR": 410, "DEU": 276, "ITA": 380, "ESP": 724,
    "NLD": 528, "FRA": 250, "SGP": 702, "TUR": 792, "THA": 764,
}
M49_TO_ISO3: dict[int, str] = {v: k for k, v in ISO3_TO_M49.items()}


class Comtrade:
    id = "un_comtrade"
    version = "v1"

    def __init__(
        self,
        api_key: str | None = None,
        reporters: Iterable[str] | None = None,
        client: httpx.Client | None = None,
    ):
        self.api_key = api_key or os.environ.get("COMTRADE_API_KEY")
        self.reporters = tuple(reporters or ISO3_TO_M49.keys())
        self.client = client or httpx.Client(timeout=60.0)

    def fetch(self, since: date | None = None) -> FetchResult:
        if not self.api_key:
            raise RuntimeError(
                "Comtrade requires a subscription key. Set COMTRADE_API_KEY "
                "after registering at https://comtradeplus.un.org/.",
            )
        year_start = since.year if since else 2015
        flows: list[Flow] = []
        for reporter in self.reporters:
            for year in range(year_start, date.today().year + 1):
                flows.extend(self._fetch_reporter_year(reporter, year))
        return FetchResult(flows=flows)

    # ---- internals -------------------------------------------------------

    def _fetch_reporter_year(self, reporter_iso3: str, year: int) -> list[Flow]:
        reporter_m49 = ISO3_TO_M49.get(reporter_iso3)
        if reporter_m49 is None:
            return []
        resp = self.client.get(
            f"{COMTRADE_V1}/C/M/HS",  # C=Commodities, M=Monthly, HS classification
            headers={"Ocp-Apim-Subscription-Key": self.api_key},
            params={
                "reporterCode": reporter_m49,
                "period": ",".join(f"{year}{m:02d}" for m in range(1, 13)),
                "cmdCode": "2709",   # HS: petroleum oils, crude
                "flowCode": "X",     # Exports
                "partnerCode": 0,    # 0 = all partners
            },
        )
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("data", []) or []
        out: list[Flow] = []
        for row in rows:
            partner = M49_TO_ISO3.get(int(row.get("partnerCode", 0)))
            if not partner:
                continue
            value = row.get("qty") or row.get("netWgt")
            if not value:
                continue
            period = str(row.get("period"))  # YYYYMM
            if len(period) != 6:
                continue
            d = monthly_iso_to_date(f"{period[:4]}-{period[4:]}")
            # qty from Comtrade for HS 2709 is usually in kg; convert later.
            out.append(Flow(
                period_start=d,
                period_end=period_end_of_month(d),
                source_entity=reporter_iso3,
                dest_entity=partner,
                commodity_id="crude_oil",
                volume=float(value),
                unit="kg",
                source_id=self.id,
            ))
        return out


def annotate_missing_flows(_sample_rows: list[dict[str, Any]]) -> str:
    """Helper for error messages when a call returns no data — gives the
    caller something actionable to log."""
    return (
        "Comtrade returned no rows. Common causes: (a) subscription tier "
        "doesn't cover monthly crude bilateral data; (b) requested year has "
        "not been reported yet; (c) reporter hasn't submitted for the period."
    )
