import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { loadLayerDataset } from '../data/loader';

const FAKE_STATIC = {
  commodity_id: 'crude_oil',
  display_name: 'Crude Oil (static)',
  unit_production: 'kbd',
  unit_flows: 'kbd',
  unit_price: 'USD/bbl',
  price_label: 'Brent',
  date_start: '2015-01',
  date_end: '2026-04',
  freshness: { production: '7d', trade: '45d', price: '24h' },
  countries: [{ iso3: 'USA', name: 'United States', lat: 39.8, lon: -98.6 }],
  production: [],
  flows: [],
  price: [],
};

const FAKE_GRAPHQL_RESPONSE = {
  data: {
    layerBundle: {
      commodityId: 'crude_oil',
      displayName: 'Crude Oil (live)',
      unitProduction: 'kbd',
      unitFlows: 'kbd',
      unitPrice: 'USD/bbl',
      priceLabel: 'Brent',
      dateStart: '2015-01',
      dateEnd: '2026-03',
      freshness: {
        production: 'live',
        trade: 'synthetic (MVP)',
        price: 'live',
        note: 'Brent + production are live EIA.',
      },
      countries: [{ iso3: 'USA', name: 'United States', lat: 39.8, lon: -98.6 }],
      production: [{ iso3: 'USA', date: '2022-03', value: 18000 }],
      flows: [{ from: 'CAN', to: 'USA', date: '2022-03', value: 3800 }],
      price: [{ date: '2022-03', value: 117.25 }],
    },
  },
};

describe('loadLayerDataset', () => {
  let originalFetch: typeof global.fetch;

  beforeEach(() => {
    originalFetch = global.fetch;
  });

  afterEach(() => {
    global.fetch = originalFetch;
    vi.unstubAllEnvs();
  });

  it('uses the static JSON path when VITE_API_URL is unset', async () => {
    vi.stubEnv('VITE_API_URL', '');
    const fetchSpy = vi.fn(async (url: string) => ({
      ok: true,
      json: async () => FAKE_STATIC,
      url,
    }));
    global.fetch = fetchSpy as unknown as typeof fetch;

    const ds = await loadLayerDataset('/data/crude_oil.json', 'crude_oil');
    expect(ds.display_name).toBe('Crude Oil (static)');
    expect(fetchSpy).toHaveBeenCalledWith('/data/crude_oil.json');
  });

  it('routes through GraphQL and rehydrates LayerDataset shape when VITE_API_URL is set', async () => {
    vi.stubEnv('VITE_API_URL', 'http://localhost:8081');
    const fetchSpy = vi.fn(async (url: string, init?: RequestInit) => {
      expect(url).toBe('http://localhost:8081/graphql');
      expect(init?.method).toBe('POST');
      const body = JSON.parse(init!.body as string);
      expect(body.variables.layerId).toBe('crude_oil');
      return {
        ok: true,
        status: 200,
        statusText: 'OK',
        json: async () => FAKE_GRAPHQL_RESPONSE,
      };
    });
    global.fetch = fetchSpy as unknown as typeof fetch;

    const ds = await loadLayerDataset('/data/crude_oil.json', 'crude_oil');
    expect(ds.display_name).toBe('Crude Oil (live)');
    expect(ds.commodity_id).toBe('crude_oil');
    expect(ds.production[0].value).toBe(18000);
    expect(ds.flows[0].from).toBe('CAN');
    expect(ds.price[0].value).toBe(117.25);
    expect(ds.freshness.note).toContain('live EIA');
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('trims a trailing slash from VITE_API_URL before appending /graphql', async () => {
    vi.stubEnv('VITE_API_URL', 'http://localhost:8081/');
    const fetchSpy = vi.fn(async (url: string) => {
      expect(url).toBe('http://localhost:8081/graphql');
      return { ok: true, json: async () => FAKE_GRAPHQL_RESPONSE };
    });
    global.fetch = fetchSpy as unknown as typeof fetch;
    await loadLayerDataset('/data/crude_oil.json', 'crude_oil');
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it('surfaces GraphQL errors', async () => {
    vi.stubEnv('VITE_API_URL', 'http://localhost:8081');
    global.fetch = (async () => ({
      ok: true,
      json: async () => ({ errors: [{ message: 'unknown layer' }] }),
    })) as unknown as typeof fetch;
    await expect(loadLayerDataset('/data/crude_oil.json', 'crude_oil'))
      .rejects.toThrow(/unknown layer/);
  });
});
