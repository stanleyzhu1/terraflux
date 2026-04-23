"""Generate a bundled crude-oil dataset for the TerraFlux MVP.

NOT a real ingestion pipeline. Produces directionally-plausible synthetic data
(shape + major patterns match public EIA / Comtrade reality) so the MVP can
demo the full UX without a live backend. Every number is approximate and some
are fabricated. The UI flags this.

Output: frontend/public/data/crude_oil.json
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path

# ---------------------------------------------------------------------------
# Static country list. lat/lon are rough centroids used as arc endpoints.
# Production baselines are kb/d, approximating ~2019 levels.
# ---------------------------------------------------------------------------

@dataclass
class Country:
    iso3: str
    name: str
    lat: float
    lon: float
    prod_base_kbd: float      # ~2019 production
    prod_drift_pct_yr: float  # annual drift (e.g. USA shale growth, VEN collapse)


COUNTRIES: list[Country] = [
    Country("USA", "United States",  39.8, -98.6, 12300, +3.0),
    Country("SAU", "Saudi Arabia",   23.9,  45.1, 11500, -0.5),
    Country("RUS", "Russia",         61.5, 105.3, 10800, -1.0),
    Country("CAN", "Canada",         56.1, -106.3, 4600, +2.0),
    Country("IRQ", "Iraq",           33.2,  43.7,  4500, +1.0),
    Country("CHN", "China",          35.0, 103.8,  3900, -0.5),
    Country("IRN", "Iran",           32.4,  53.7,  3400, -3.0),
    Country("ARE", "United Arab Emirates", 23.4, 53.8, 3100, +1.5),
    Country("KWT", "Kuwait",         29.3,  47.5,  2700, 0.0),
    Country("BRA", "Brazil",         -10.8, -53.1, 2600, +4.0),
    Country("NOR", "Norway",         60.5,   8.5,  2000, +2.0),
    Country("MEX", "Mexico",         23.6, -102.5, 1800, -2.5),
    Country("KAZ", "Kazakhstan",     48.0,  67.0,  1800, +1.0),
    Country("NGA", "Nigeria",         9.1,   8.7,  1700, -3.0),
    Country("QAT", "Qatar",          25.3,  51.2,  1500, +1.0),
    Country("DZA", "Algeria",        28.0,   2.6,  1400, -1.0),
    Country("AGO", "Angola",        -11.2,  17.9,  1300, -4.0),
    Country("GBR", "United Kingdom", 55.4,  -3.4,  1000, -2.0),
    Country("COL", "Colombia",        4.6, -74.3,   850, -1.0),
    Country("OMN", "Oman",           21.5,  55.9,   950, +0.5),
    Country("LBY", "Libya",          26.3,  17.2,  1100, -5.0),  # volatile
    Country("VEN", "Venezuela",       6.4, -66.6,   700, -10.0), # collapsing
    Country("IND", "India",          20.6,  78.9,   650, -1.0),
    Country("IDN", "Indonesia",      -0.8, 113.9,   700, -2.0),
    Country("ECU", "Ecuador",        -1.8, -78.2,   500, -1.0),
    # --- Major importers that produce little but anchor flows ---
    Country("JPN", "Japan",          36.2, 138.3,    10, 0.0),
    Country("KOR", "South Korea",    35.9, 127.8,    10, 0.0),
    Country("DEU", "Germany",        51.2,  10.5,    40, -3.0),
    Country("ITA", "Italy",          41.9,  12.6,    60, -2.0),
    Country("ESP", "Spain",          40.5,  -3.7,     5, 0.0),
    Country("NLD", "Netherlands",    52.1,   5.3,    30, 0.0),  # hub / re-exports
    Country("FRA", "France",         46.2,   2.2,    20, -2.0),
    Country("SGP", "Singapore",       1.35, 103.8,    0, 0.0),  # hub only
    Country("TUR", "Turkey",         38.9,  35.2,    50, 0.0),
    Country("THA", "Thailand",       15.9, 101.0,   250, -2.0),
]

COUNTRY_BY_ISO = {c.iso3: c for c in COUNTRIES}

# ---------------------------------------------------------------------------
# Bilateral flow network. Volumes are rough kb/d baselines; the year_curve
# captures real-world shifts (Russia→EU collapse in 2022 etc.).
# Format: (from, to, baseline_kbd, year_curve)
#   year_curve: dict year -> multiplier on baseline, linearly interpolated.
# ---------------------------------------------------------------------------

Curve = dict[int, float]

def _flat() -> Curve:
    return {2015: 1.0, 2026: 1.0}


FLOWS: list[tuple[str, str, float, Curve]] = [
    # Saudi exports — dominant to Asia, some to US pre-shale
    ("SAU", "CHN", 1200, {2015: 0.9, 2019: 1.2, 2022: 1.4, 2026: 1.3}),
    ("SAU", "JPN", 1100, {2015: 1.1, 2020: 0.9, 2026: 0.85}),
    ("SAU", "KOR",  850, {2015: 1.0, 2020: 0.95, 2026: 0.95}),
    ("SAU", "IND",  750, {2015: 0.9, 2020: 1.1, 2022: 0.85, 2026: 0.75}),
    ("SAU", "USA",  900, {2015: 1.1, 2019: 0.6, 2022: 0.4, 2026: 0.35}),
    ("SAU", "NLD",  320, _flat()),
    ("SAU", "SGP",  240, _flat()),
    # Russia — EU heavy pre-2022, then pivots to China/India
    ("RUS", "DEU", 700, {2015: 1.1, 2021: 1.0, 2022: 0.4, 2023: 0.05, 2026: 0.05}),
    ("RUS", "NLD", 600, {2015: 1.0, 2022: 0.3, 2023: 0.05, 2026: 0.05}),
    ("RUS", "ITA", 380, {2015: 1.0, 2022: 0.5, 2023: 0.1, 2026: 0.1}),
    ("RUS", "FRA", 200, {2015: 1.0, 2022: 0.4, 2023: 0.1, 2026: 0.1}),
    ("RUS", "CHN", 800, {2015: 0.7, 2020: 1.0, 2023: 1.8, 2026: 2.0}),
    ("RUS", "IND", 100, {2015: 0.2, 2022: 0.3, 2023: 4.0, 2026: 4.5}),
    ("RUS", "TUR", 250, {2015: 0.9, 2022: 1.0, 2023: 1.6, 2026: 1.4}),
    # US exports — start small, grow steadily after 2015 export ban lift
    ("USA", "CHN", 200, {2015: 0.05, 2017: 0.3, 2019: 1.0, 2022: 1.3, 2026: 1.5}),
    ("USA", "KOR", 350, {2015: 0.1, 2019: 1.0, 2022: 1.2, 2026: 1.4}),
    ("USA", "NLD", 550, {2015: 0.1, 2019: 0.9, 2022: 1.8, 2026: 2.2}),
    ("USA", "GBR", 300, {2015: 0.1, 2022: 1.3, 2026: 1.5}),
    ("USA", "DEU", 180, {2015: 0.05, 2022: 1.6, 2023: 2.2, 2026: 2.4}),
    ("USA", "IND", 400, {2015: 0.05, 2019: 0.9, 2022: 1.1, 2026: 1.3}),
    ("USA", "JPN", 200, {2015: 0.05, 2019: 0.9, 2026: 1.2}),
    ("USA", "SGP", 250, {2015: 0.1, 2022: 1.3, 2026: 1.6}),
    ("USA", "ITA", 220, {2015: 0.1, 2022: 1.5, 2026: 1.7}),
    ("USA", "ESP", 160, {2015: 0.1, 2022: 1.6, 2026: 1.8}),
    # Canada — almost all flows to USA
    ("CAN", "USA", 3800, {2015: 0.9, 2019: 1.1, 2026: 1.3}),
    # Mexico — USA + a little Asia
    ("MEX", "USA", 650, {2015: 1.2, 2021: 0.9, 2026: 0.8}),
    ("MEX", "ESP", 80, _flat()),
    ("MEX", "IND", 120, _flat()),
    # Iraq — China, India, EU
    ("IRQ", "CHN", 900, {2015: 0.8, 2020: 1.1, 2026: 1.2}),
    ("IRQ", "IND", 800, {2015: 0.9, 2021: 1.1, 2026: 1.1}),
    ("IRQ", "KOR", 300, _flat()),
    ("IRQ", "ITA", 220, _flat()),
    ("IRQ", "ESP", 160, _flat()),
    ("IRQ", "USA", 300, {2015: 1.1, 2020: 0.5, 2026: 0.4}),
    # UAE — mostly Asia
    ("ARE", "JPN", 700, _flat()),
    ("ARE", "CHN", 500, {2015: 0.8, 2023: 1.2, 2026: 1.3}),
    ("ARE", "IND", 400, _flat()),
    ("ARE", "KOR", 300, _flat()),
    ("ARE", "THA", 150, _flat()),
    # Kuwait — Asia-heavy
    ("KWT", "CHN", 450, _flat()),
    ("KWT", "JPN", 300, _flat()),
    ("KWT", "KOR", 280, _flat()),
    ("KWT", "IND", 250, _flat()),
    # Iran — constrained by sanctions, mostly to China
    ("IRN", "CHN", 600, {2015: 0.9, 2018: 1.1, 2019: 0.2, 2021: 0.6, 2026: 1.4}),
    ("IRN", "IND", 300, {2015: 0.9, 2019: 0.0, 2022: 0.0, 2026: 0.0}),
    # Norway — to EU + UK
    ("NOR", "GBR", 500, _flat()),
    ("NOR", "DEU", 350, {2015: 1.0, 2022: 1.4, 2026: 1.3}),
    ("NOR", "NLD", 450, {2015: 1.0, 2022: 1.5, 2026: 1.4}),
    ("NOR", "FRA", 200, {2015: 1.0, 2022: 1.3, 2026: 1.2}),
    ("NOR", "ITA", 80,  _flat()),
    # Brazil — diversified exports
    ("BRA", "CHN", 600, {2015: 0.6, 2020: 1.2, 2026: 1.5}),
    ("BRA", "USA", 220, _flat()),
    ("BRA", "IND", 150, _flat()),
    ("BRA", "ESP", 100, _flat()),
    ("BRA", "NLD", 140, _flat()),
    # Nigeria — EU + India
    ("NGA", "IND", 400, _flat()),
    ("NGA", "ESP", 200, _flat()),
    ("NGA", "NLD", 180, {2015: 1.0, 2022: 1.3, 2026: 1.2}),
    ("NGA", "FRA", 150, _flat()),
    ("NGA", "USA", 100, {2015: 1.1, 2020: 0.7, 2026: 0.5}),
    # Kazakhstan — through Russia to Europe; China direct
    ("KAZ", "ITA", 350, _flat()),
    ("KAZ", "NLD", 280, _flat()),
    ("KAZ", "CHN", 200, _flat()),
    ("KAZ", "FRA", 120, _flat()),
    # Angola — China-heavy
    ("AGO", "CHN", 900, {2015: 1.1, 2020: 0.9, 2026: 0.7}),
    ("AGO", "IND", 180, _flat()),
    # Algeria — EU
    ("DZA", "ITA", 220, _flat()),
    ("DZA", "ESP", 180, _flat()),
    ("DZA", "FRA", 130, _flat()),
    ("DZA", "TUR", 90,  _flat()),
    # Qatar — mostly LNG IRL, here small crude flows
    ("QAT", "JPN", 200, _flat()),
    ("QAT", "KOR", 150, _flat()),
    ("QAT", "THA", 100, _flat()),
    # Libya — volatile
    ("LBY", "ITA", 350, {2015: 1.0, 2020: 0.3, 2021: 0.9, 2026: 0.8}),
    ("LBY", "ESP", 150, {2015: 1.0, 2020: 0.4, 2026: 0.9}),
    ("LBY", "DEU", 120, {2015: 1.0, 2020: 0.3, 2026: 0.9}),
    # UK — declines over time
    ("GBR", "NLD", 300, {2015: 1.1, 2026: 0.8}),
    ("GBR", "DEU", 150, {2015: 1.1, 2026: 0.7}),
    # Oman
    ("OMN", "CHN", 700, _flat()),
    ("OMN", "IND", 150, _flat()),
    # Colombia
    ("COL", "USA", 400, _flat()),
    ("COL", "CHN", 150, _flat()),
    # Ecuador
    ("ECU", "USA", 250, _flat()),
    ("ECU", "CHN", 150, _flat()),
    # Venezuela — collapse
    ("VEN", "USA", 400, {2015: 1.2, 2018: 0.8, 2019: 0.2, 2022: 0.1, 2026: 0.4}),
    ("VEN", "CHN", 300, {2015: 1.0, 2022: 0.6, 2026: 0.7}),
    ("VEN", "IND", 250, {2015: 1.0, 2020: 0.5, 2026: 0.6}),
    # Indonesia — small exports, mostly consumed
    ("IDN", "CHN", 150, _flat()),
    ("IDN", "SGP", 100, _flat()),
]

# ---------------------------------------------------------------------------
# Price series — monthly Brent spot (USD/bbl). Anchor points then interpolate.
# ---------------------------------------------------------------------------

PRICE_ANCHORS: list[tuple[str, float]] = [
    ("2015-01", 48.0), ("2015-06", 62.0), ("2016-01", 31.0), ("2016-06", 48.0),
    ("2017-01", 55.0), ("2017-06", 47.0), ("2018-01", 69.0), ("2018-06", 75.0),
    ("2018-10", 81.0), ("2019-01", 59.0), ("2019-06", 63.0), ("2020-01", 64.0),
    ("2020-04", 18.0), ("2020-06", 40.0), ("2020-12", 50.0), ("2021-06", 73.0),
    ("2021-12", 75.0), ("2022-03", 117.0), ("2022-06", 118.0), ("2022-09", 90.0),
    ("2022-12", 81.0), ("2023-06", 75.0), ("2023-10", 90.0), ("2024-01", 80.0),
    ("2024-06", 82.0), ("2024-12", 74.0), ("2025-06", 78.0), ("2026-04", 82.0),
]


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def month_range(start: date, end: date) -> list[date]:
    months = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(date(y, m, 1))
        m += 1
        if m == 13:
            m, y = 1, y + 1
    return months


def fmt_month(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def fractional_year(d: date) -> float:
    return d.year + (d.month - 1) / 12.0


def curve_value(curve: Curve, fy: float) -> float:
    xs = sorted(curve.keys())
    if fy <= xs[0]:
        return curve[xs[0]]
    if fy >= xs[-1]:
        return curve[xs[-1]]
    for i in range(len(xs) - 1):
        x0, x1 = xs[i], xs[i + 1]
        if x0 <= fy <= x1:
            t = (fy - x0) / (x1 - x0)
            return curve[x0] * (1 - t) + curve[x1] * t
    return 1.0


def seasonal(month: int, amplitude: float = 0.06) -> float:
    # Mild seasonality; some exporters ramp in winter (Northern Hemisphere).
    return 1.0 + amplitude * math.sin(2 * math.pi * (month - 1) / 12.0)


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build() -> dict:
    start = date(2015, 1, 1)
    end = date(2026, 4, 1)
    months = month_range(start, end)

    # Production: drift + seasonality + small noise (deterministic from iso3 + month).
    production = []
    for c in COUNTRIES:
        for d in months:
            fy = fractional_year(d) - 2019  # 2019 is the baseline year
            drift = math.pow(1.0 + c.prod_drift_pct_yr / 100.0, fy)
            season = seasonal(d.month)
            # Deterministic pseudo-noise.
            noise = 1.0 + 0.02 * math.sin(hash((c.iso3, d.year, d.month)) % 1000 / 159.0)
            val = c.prod_base_kbd * drift * season * noise
            production.append({
                "iso3": c.iso3,
                "date": fmt_month(d),
                "value": round(max(0.0, val), 1),
            })

    # Flows: baseline * year_curve * mild seasonality.
    flows = []
    for (src, dst, base, curve) in FLOWS:
        for d in months:
            fy = fractional_year(d)
            mul = curve_value(curve, fy)
            season = seasonal(d.month, amplitude=0.04)
            val = base * mul * season
            if val < 5:
                continue
            flows.append({
                "from": src,
                "to": dst,
                "date": fmt_month(d),
                "value": round(val, 1),
            })

    # Price: linear interpolation between anchors.
    anchor_map = {a: v for a, v in PRICE_ANCHORS}
    anchor_dates = sorted(anchor_map.keys())
    def anchor_fy(s: str) -> float:
        y, m = s.split("-")
        return int(y) + (int(m) - 1) / 12.0

    prices = []
    for d in months:
        key = fmt_month(d)
        if key in anchor_map:
            prices.append({"date": key, "value": anchor_map[key]})
            continue
        fy = fractional_year(d)
        # find bracketing anchors
        before = max((a for a in anchor_dates if anchor_fy(a) <= fy), default=anchor_dates[0])
        after = min((a for a in anchor_dates if anchor_fy(a) >= fy), default=anchor_dates[-1])
        if before == after:
            v = anchor_map[before]
        else:
            t = (fy - anchor_fy(before)) / (anchor_fy(after) - anchor_fy(before))
            v = anchor_map[before] * (1 - t) + anchor_map[after] * t
        prices.append({"date": key, "value": round(v, 2)})

    return {
        "commodity_id": "crude_oil",
        "display_name": "Crude Oil",
        "unit_production": "kbd",
        "unit_flows": "kbd",
        "unit_price": "USD/bbl",
        "price_label": "Brent",
        "date_start": fmt_month(start),
        "date_end": fmt_month(end),
        "freshness": {
            "production": "7d",
            "trade": "45d",
            "price": "24h",
            "note": "MVP uses bundled synthetic data. Freshness SLAs are targets, not actual.",
        },
        "countries": [asdict(c) for c in COUNTRIES],
        "production": production,
        "flows": flows,
        "price": prices,
    }


def main() -> None:
    override = os.environ.get("TERRAFLUX_DATA_OUT")
    if override:
        out = Path(override)
    else:
        out = Path(__file__).resolve().parents[1] / "frontend" / "public" / "data" / "crude_oil.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    out.write_text(json.dumps(data, separators=(",", ":")))
    size_kb = out.stat().st_size / 1024
    print(f"wrote {out} ({size_kb:.0f} KB)")
    print(f"  {len(data['countries'])} countries")
    print(f"  {len(data['production'])} production rows")
    print(f"  {len(data['flows'])} flow rows")
    print(f"  {len(data['price'])} price rows")


if __name__ == "__main__":
    main()
