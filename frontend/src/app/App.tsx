import { useEffect, useMemo, useState } from 'react';
import { MapCanvas } from '../map/MapCanvas';
import { LeftRail } from '../panels/LeftRail';
import { CountryPanel } from '../panels/CountryPanel';
import { Timeline } from '../timeline/Timeline';
import { TopBar } from './TopBar';
import { useAppStore } from './store';
import { applyToLocation, parseUrlState, pickUrlState } from './urlSync';
import { loadCountryGeo, loadLayerDataset } from '../data/loader';
import type { CountryGeo } from '../data/loader';
import type { LayerDataset } from '../data/types';
import { getLayer } from '../layers/registry';
import { worldState } from '../data/queries';

export function App() {
  const layerId = useAppStore((s) => s.layerId);
  const date = useAppStore((s) => s.date);
  const hydrate = useAppStore((s) => s.hydrate);

  const [geo, setGeo] = useState<CountryGeo | null>(null);
  const [dataset, setDataset] = useState<LayerDataset | null>(null);
  const [error, setError] = useState<string | null>(null);

  // One-time: hydrate store from URL
  useEffect(() => {
    const initial = parseUrlState(window.location.search);
    hydrate(initial);
  }, [hydrate]);

  // Subscribe store -> URL
  useEffect(() => {
    return useAppStore.subscribe((s) => applyToLocation(pickUrlState(s)));
  }, []);

  // Load country polygons once
  useEffect(() => {
    let cancelled = false;
    loadCountryGeo()
      .then((g) => { if (!cancelled) setGeo(g); })
      .catch((e) => { if (!cancelled) setError(String(e)); });
    return () => { cancelled = true; };
  }, []);

  // Load dataset when layer changes (only ready layers have data_url)
  useEffect(() => {
    const manifest = getLayer(layerId);
    if (!manifest?.data_url) {
      setDataset(null);
      return;
    }
    let cancelled = false;
    setDataset(null);
    loadLayerDataset(manifest.data_url, manifest.id)
      .then((d) => { if (!cancelled) setDataset(d); })
      .catch((e) => { if (!cancelled) setError(String(e)); });
    return () => { cancelled = true; };
  }, [layerId]);

  const price = useMemo(
    () => dataset ? worldState(dataset, date).price : null,
    [dataset, date],
  );

  return (
    <div className="app-shell">
      <TopBar dataset={dataset} price={price} />
      <LeftRail />
      {dataset && geo ? (
        <>
          <MapCanvas dataset={dataset} geo={geo} />
          <CountryPanel dataset={dataset} />
          <Timeline dataset={dataset} />
        </>
      ) : (
        <>
          <div className="map-area" style={{ gridArea: 'map' }}>
            <div className="loading-overlay">
              {error ?? `Loading ${getLayer(layerId)?.display_name ?? 'data'}…`}
            </div>
          </div>
          <aside className="rightpanel" style={{ gridArea: 'rightpanel' }}>
            <div className="rightpanel__empty">
              {getLayer(layerId)?.status === 'coming_soon'
                ? `${getLayer(layerId)?.display_name} layer is not shipped in v1 MVP. Select Crude Oil on the left.`
                : 'Loading…'}
            </div>
          </aside>
          <footer className="timeline" style={{ gridArea: 'timeline' }} />
        </>
      )}
    </div>
  );
}
