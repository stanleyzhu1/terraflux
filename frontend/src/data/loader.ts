import type { FeatureCollection, MultiPolygon, Polygon } from 'geojson';
import { feature } from 'topojson-client';
import type { Topology } from 'topojson-specification';
import type { LayerDataset, CountryFeatureProperties } from './types';
import { loadLayerDatasetFromApi } from './api';

export type CountryGeo = FeatureCollection<Polygon | MultiPolygon, CountryFeatureProperties>;

/** Map world-atlas numeric country codes (ISO 3166-1 numeric) → ISO3. */
import iso3166 from './iso3166';

/** Read the layer dataset. If VITE_API_URL is configured, use the Rust
 *  GraphQL API; otherwise fall back to the bundled static JSON so
 *  frontend-only demos still work. */
export async function loadLayerDataset(
  staticUrl: string,
  layerId: string,
): Promise<LayerDataset> {
  const apiBase = import.meta.env.VITE_API_URL as string | undefined;
  if (apiBase) {
    return loadLayerDatasetFromApi(`${apiBase.replace(/\/$/, '')}/graphql`, layerId);
  }
  const res = await fetch(staticUrl);
  if (!res.ok) throw new Error(`Failed to load ${staticUrl}: ${res.status}`);
  return res.json();
}

export async function loadCountryGeo(): Promise<CountryGeo> {
  const mod = await import('world-atlas/countries-110m.json');
  const topo = (mod.default ?? mod) as unknown as Topology;
  const raw = feature(topo, topo.objects.countries) as FeatureCollection<
    Polygon | MultiPolygon,
    { name: string }
  >;
  // Reshape properties to include iso3 where known. world-atlas uses numeric
  // country codes as feature ids.
  const features = raw.features.map((f) => {
    const numericId = typeof f.id === 'number' ? f.id : Number(f.id);
    const iso3 = iso3166.numericToIso3[numericId] ?? '';
    return {
      ...f,
      properties: {
        iso3,
        name: f.properties?.name ?? iso3,
      } as CountryFeatureProperties,
    };
  });
  return { type: 'FeatureCollection', features };
}
