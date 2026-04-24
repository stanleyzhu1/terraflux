/**
 * Minimal GraphQL client. Nothing fancy — one POST, typed response. A
 * library like urql only pays off once multiple components issue their
 * own queries; with a single bulk loader, a hand-rolled fetch is cleaner.
 */

import type { LayerDataset } from './types';

export interface GraphQLError {
  message: string;
}

export interface GraphQLResponse<T> {
  data?: T;
  errors?: GraphQLError[];
}

export async function graphqlRequest<T>(
  endpoint: string,
  query: string,
  variables: Record<string, unknown> = {},
): Promise<T> {
  const res = await fetch(endpoint, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ query, variables }),
  });
  if (!res.ok) {
    throw new Error(`GraphQL HTTP ${res.status} ${res.statusText}`);
  }
  const payload = (await res.json()) as GraphQLResponse<T>;
  if (payload.errors?.length) {
    throw new Error(`GraphQL: ${payload.errors.map((e) => e.message).join('; ')}`);
  }
  if (!payload.data) {
    throw new Error('GraphQL: empty response');
  }
  return payload.data;
}

const LAYER_BUNDLE_QUERY = `
  query LayerBundle($layerId: ID!) {
    layerBundle(layerId: $layerId) {
      commodityId displayName
      unitProduction unitFlows unitPrice
      priceLabel dateStart dateEnd
      freshness { production trade price note }
      countries { iso3 name lat lon }
      production { iso3 date value }
      flows { from to date value }
      price { date value }
    }
  }
`;

interface LayerBundleResponse {
  layerBundle: {
    commodityId: string;
    displayName: string;
    unitProduction: string;
    unitFlows: string;
    unitPrice: string;
    priceLabel: string;
    dateStart: string;
    dateEnd: string;
    freshness: {
      production: string;
      trade: string;
      price: string;
      note: string | null;
    };
    countries: { iso3: string; name: string; lat: number; lon: number }[];
    production: { iso3: string; date: string; value: number }[];
    flows: { from: string; to: string; date: string; value: number }[];
    price: { date: string; value: number }[];
  };
}

/** Convert the GraphQL shape to the in-memory `LayerDataset` shape that the
 *  frontend already consumes. The two are intentionally close; this mapper
 *  exists only to rename the top-level fields (camelCase → snake_case). */
export async function loadLayerDatasetFromApi(
  endpoint: string,
  layerId: string,
): Promise<LayerDataset> {
  const { layerBundle: b } = await graphqlRequest<LayerBundleResponse>(
    endpoint,
    LAYER_BUNDLE_QUERY,
    { layerId },
  );
  return {
    commodity_id: b.commodityId,
    display_name: b.displayName,
    unit_production: b.unitProduction,
    unit_flows: b.unitFlows,
    unit_price: b.unitPrice,
    price_label: b.priceLabel,
    date_start: b.dateStart,
    date_end: b.dateEnd,
    freshness: {
      production: b.freshness.production,
      trade: b.freshness.trade,
      price: b.freshness.price,
      note: b.freshness.note ?? undefined,
    },
    countries: b.countries,
    production: b.production,
    flows: b.flows,
    price: b.price,
  };
}
