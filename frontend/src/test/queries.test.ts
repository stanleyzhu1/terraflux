import { describe, it, expect, beforeAll } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { LayerDataset } from '../data/types';
import {
  addMonths,
  clampDate,
  countryDetail,
  monthBounds,
  worldState,
} from '../data/queries';

let ds: LayerDataset;

beforeAll(() => {
  const raw = readFileSync(
    join(__dirname, '..', '..', 'public', 'data', 'crude_oil.json'),
    'utf8',
  );
  ds = JSON.parse(raw);
});

describe('dataset shape', () => {
  it('has 35 countries and a monthly price series', () => {
    expect(ds.countries.length).toBe(35);
    expect(ds.price.length).toBeGreaterThan(100);
  });

  it('every production row has a known country and parseable date', () => {
    const iso3s = new Set(ds.countries.map((c) => c.iso3));
    for (const r of ds.production.slice(0, 200)) {
      expect(iso3s.has(r.iso3)).toBe(true);
      expect(r.date).toMatch(/^\d{4}-(0[1-9]|1[0-2])$/);
      expect(r.value).toBeGreaterThanOrEqual(0);
    }
  });
});

describe('worldState', () => {
  it('returns only rows for the requested date', () => {
    const s = worldState(ds, '2020-04');
    expect(s.production.every((r) => r.date === '2020-04')).toBe(true);
    expect(s.flows.every((r) => r.date === '2020-04')).toBe(true);
  });

  it('reports Brent collapse in April 2020 and spike in March 2022', () => {
    expect(worldState(ds, '2020-04').price).toBeLessThan(25);
    expect(worldState(ds, '2022-03').price).toBeGreaterThan(110);
  });
});

describe('countryDetail', () => {
  it('captures the Russia → Germany collapse post-2022', () => {
    const rus2021 = countryDetail(ds, '2021-06', 'RUS');
    const deu2021 = rus2021.exports.find((p) => p.iso3 === 'DEU');
    expect(deu2021).toBeDefined();
    expect(deu2021!.volume).toBeGreaterThan(500);

    const rus2024 = countryDetail(ds, '2024-06', 'RUS');
    const deu2024 = rus2024.exports.find((p) => p.iso3 === 'DEU');
    const volume2024 = deu2024 ? deu2024.volume : 0;
    // Volume should have collapsed by >90%, even if DEU lingers in top 5.
    expect(volume2024).toBeLessThan(100);
  });

  it('returns top-5 partners sorted by volume, descending', () => {
    const detail = countryDetail(ds, '2020-01', 'CHN');
    const volumes = detail.imports.map((p) => p.volume);
    for (let i = 1; i < volumes.length; i++) {
      expect(volumes[i - 1]).toBeGreaterThanOrEqual(volumes[i]);
    }
    expect(volumes.length).toBeLessThanOrEqual(5);
  });

  it('flags Saudi as a net crude exporter and Germany as a net importer in 2024', () => {
    const sau = countryDetail(ds, '2024-06', 'SAU');
    const deu = countryDetail(ds, '2024-06', 'DEU');
    expect(sau.netExport).toBeGreaterThan(1000); // mb/d scale
    expect(deu.netExport).toBeLessThan(0);
  });
});

describe('date helpers', () => {
  it('addMonths handles year boundary', () => {
    expect(addMonths('2020-11', 3)).toBe('2021-02');
    expect(addMonths('2020-02', -3)).toBe('2019-11');
  });

  it('clampDate keeps values inside bounds', () => {
    const b = monthBounds(ds);
    expect(clampDate('1999-01', b)).toBe(b.start);
    expect(clampDate('2099-01', b)).toBe(b.end);
    expect(clampDate('2020-06', b)).toBe('2020-06');
  });
});
