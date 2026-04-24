export type Iso3 = string;
export type MonthKey = string; // "YYYY-MM"

export interface CountryMeta {
  iso3: Iso3;
  name: string;
  lat: number;
  lon: number;
  // Only emitted by the synthetic data generator; the GraphQL API omits them.
  prod_base_kbd?: number;
  prod_drift_pct_yr?: number;
}

export interface ProductionRow { iso3: Iso3; date: MonthKey; value: number; }
export interface FlowRow { from: Iso3; to: Iso3; date: MonthKey; value: number; }
export interface PriceRow { date: MonthKey; value: number; }

export interface FreshnessInfo {
  production: string;
  trade: string;
  price: string;
  note?: string;
}

export interface LayerDataset {
  commodity_id: string;
  display_name: string;
  unit_production: string;
  unit_flows: string;
  unit_price: string;
  price_label: string;
  date_start: MonthKey;
  date_end: MonthKey;
  freshness: FreshnessInfo;
  countries: CountryMeta[];
  production: ProductionRow[];
  flows: FlowRow[];
  price: PriceRow[];
}

export interface CountryFeatureProperties {
  iso3: Iso3;
  name: string;
  production?: number;
}
