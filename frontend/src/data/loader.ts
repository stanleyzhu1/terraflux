import type { FeatureCollection, MultiPolygon, Polygon } from 'geojson';
import { feature } from 'topojson-client';
import type { Topology } from 'topojson-specification';
import type { LayerDataset, CountryFeatureProperties } from './types';

export type CountryGeo = FeatureCollection<Polygon | MultiPolygon, CountryFeatureProperties>;

/** Map world-atlas numeric country codes (ISO 3166-1 numeric) → ISO3. */
import iso3166 from './iso3166';

export async function loadLayerDataset(url: string): Promise<LayerDataset> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load ${url}: ${res.status}`);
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
