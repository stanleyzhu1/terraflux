/**
 * Pure query helpers over a LayerDataset.
 * These mirror the shape of the GraphQL resolvers in the system design spec
 * (worldState, country, timeline) so the eventual backend can drop in without
 * changing the UI.
 */

import type { FlowRow, LayerDataset, MonthKey, ProductionRow, Iso3, PriceRow } from './types';

export interface WorldState {
  date: MonthKey;
  production: ProductionRow[]; // for active date
  flows: FlowRow[];            // for active date
  price: number | null;
}

export function worldState(ds: LayerDataset, date: MonthKey): WorldState {
  const production = ds.production.filter((r) => r.date === date);
  const flows = ds.flows.filter((r) => r.date === date);
  const pr = ds.price.find((r) => r.date === date);
  return { date, production, flows, price: pr ? pr.value : null };
}

export interface BilateralPartner {
  iso3: Iso3;
  volume: number;
}

export interface CountryDetail {
  iso3: Iso3;
  production: number | null;
  imports: BilateralPartner[];   // top partners by volume
  exports: BilateralPartner[];
  trend: ProductionRow[];        // full production series
  netExport: number | null;      // exports - imports (kbd)
}

export function countryDetail(ds: LayerDataset, date: MonthKey, iso3: Iso3, topN = 5): CountryDetail {
  const prodRow = ds.production.find((r) => r.iso3 === iso3 && r.date === date);
  const imports = ds.flows
    .filter((r) => r.to === iso3 && r.date === date)
    .sort((a, b) => b.value - a.value)
    .slice(0, topN)
    .map((r) => ({ iso3: r.from, volume: r.value }));
  const exports_ = ds.flows
    .filter((r) => r.from === iso3 && r.date === date)
    .sort((a, b) => b.value - a.value)
    .slice(0, topN)
    .map((r) => ({ iso3: r.to, volume: r.value }));
  const totalImports = ds.flows
    .filter((r) => r.to === iso3 && r.date === date)
    .reduce((s, r) => s + r.value, 0);
  const totalExports = ds.flows
    .filter((r) => r.from === iso3 && r.date === date)
    .reduce((s, r) => s + r.value, 0);
  const trend = ds.production.filter((r) => r.iso3 === iso3);
  return {
    iso3,
    production: prodRow ? prodRow.value : null,
    imports,
    exports: exports_,
    trend,
    netExport: prodRow !== undefined ? totalExports - totalImports : null,
  };
}

export interface MonthBounds { start: MonthKey; end: MonthKey; all: MonthKey[]; }

export function monthBounds(ds: LayerDataset): MonthBounds {
  const all = ds.price.map((r) => r.date);
  return { start: all[0], end: all[all.length - 1], all };
}

export function priceSeries(ds: LayerDataset): PriceRow[] {
  return ds.price;
}

export function indexOfDate(all: MonthKey[], date: MonthKey): number {
  const i = all.indexOf(date);
  return i === -1 ? 0 : i;
}

export function addMonths(date: MonthKey, delta: number): MonthKey {
  const [y, m] = date.split('-').map(Number);
  const total = y * 12 + (m - 1) + delta;
  const ny = Math.floor(total / 12);
  const nm = (total % 12) + 1;
  return `${String(ny).padStart(4, '0')}-${String(nm).padStart(2, '0')}`;
}

export function clampDate(date: MonthKey, bounds: MonthBounds): MonthKey {
  if (date < bounds.start) return bounds.start;
  if (date > bounds.end) return bounds.end;
  return date;
}

export function findCountryName(ds: LayerDataset, iso3: Iso3): string {
  return ds.countries.find((c) => c.iso3 === iso3)?.name ?? iso3;
}

export function findCountryCoords(ds: LayerDataset, iso3: Iso3): [number, number] | null {
  const c = ds.countries.find((c) => c.iso3 === iso3);
  return c ? [c.lon, c.lat] : null;
}
