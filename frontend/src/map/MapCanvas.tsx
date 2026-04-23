import { useMemo } from 'react';
import DeckGL from '@deck.gl/react';
import { GeoJsonLayer, ArcLayer } from '@deck.gl/layers';
import type { PickingInfo } from '@deck.gl/core';
import { useAppStore } from '../app/store';
import type { CountryFeatureProperties, LayerDataset } from '../data/types';
import { worldState, findCountryCoords } from '../data/queries';
import type { CountryGeo } from '../data/loader';
import { getLayer } from '../layers/registry';

interface Props {
  dataset: LayerDataset;
  geo: CountryGeo;
}

const INITIAL_VIEW_STATE = {
  longitude: 15,
  latitude: 25,
  zoom: 1.6,
  pitch: 0,
  bearing: 0,
};

export function MapCanvas({ dataset, geo }: Props) {
  const date = useAppStore((s) => s.date);
  const layerId = useAppStore((s) => s.layerId);
  const selected = useAppStore((s) => s.selectedCountry);
  const selectCountry = useAppStore((s) => s.selectCountry);

  const manifest = getLayer(layerId);
  const rampLight = manifest?.color_ramp[0] ?? '#FAC775';
  const rampMid = manifest?.color_ramp[1] ?? '#EF9F27';
  const rampDark = manifest?.color_ramp[2] ?? '#BA7517';

  const state = useMemo(() => worldState(dataset, date), [dataset, date]);

  const prodByIso = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of state.production) m.set(r.iso3, r.value);
    return m;
  }, [state.production]);

  const maxProd = useMemo(() => {
    let max = 0;
    for (const v of prodByIso.values()) if (v > max) max = v;
    return max || 1;
  }, [prodByIso]);

  // Arcs — convert flows to coord pairs via country centroids.
  const arcData = useMemo(() => {
    return state.flows
      .map((f) => {
        const from = findCountryCoords(dataset, f.from);
        const to = findCountryCoords(dataset, f.to);
        if (!from || !to) return null;
        return { from, to, value: f.value, src: f.from, dst: f.to };
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);
  }, [dataset, state.flows]);

  const maxFlow = useMemo(
    () => arcData.reduce((m, r) => Math.max(m, r.value), 0) || 1,
    [arcData],
  );

  const layers = [
    new GeoJsonLayer<CountryFeatureProperties>({
      id: 'countries',
      data: geo,
      pickable: true,
      stroked: true,
      filled: true,
      getFillColor: (f) => {
        const iso3 = f.properties.iso3;
        if (!iso3) return [30, 42, 62, 180];
        const isSelected = selected && iso3 === selected;
        const isConnected = selected && state.flows.some(
          (fl) => (fl.from === selected && fl.to === iso3) || (fl.to === selected && fl.from === iso3),
        );
        if (selected && !isSelected && !isConnected) return [22, 30, 46, 180];
        const prod = prodByIso.get(iso3) ?? 0;
        if (prod === 0) return [38, 50, 70, 200];
        const t = Math.min(1, Math.log10(1 + prod) / Math.log10(1 + maxProd));
        return lerpColor(rampLight, rampDark, t, 210);
      },
      getLineColor: (f) => {
        if (selected && f.properties.iso3 === selected) return [250, 238, 218, 255];
        return [34, 48, 74, 180];
      },
      getLineWidth: (f) => (selected && f.properties.iso3 === selected ? 2 : 0.5),
      lineWidthUnits: 'pixels',
      onClick: (info: PickingInfo) => {
        const iso3 = (info.object?.properties as CountryFeatureProperties | undefined)?.iso3;
        if (iso3) selectCountry(iso3);
        else selectCountry(null);
      },
      updateTriggers: {
        getFillColor: [prodByIso, maxProd, selected, rampLight, rampDark, state.flows],
        getLineColor: [selected],
        getLineWidth: [selected],
      },
    }),
    new ArcLayer<(typeof arcData)[number]>({
      id: 'flows',
      data: arcData,
      pickable: false,
      getSourcePosition: (d) => d.from,
      getTargetPosition: (d) => d.to,
      getSourceColor: () => hexToRgba(rampMid, 210),
      getTargetColor: () => hexToRgba(rampLight, 180),
      getWidth: (d) => {
        const scaled = 0.5 + 3.5 * Math.sqrt(d.value / maxFlow);
        if (!selected) return scaled;
        const involved = d.src === selected || d.dst === selected;
        return involved ? scaled * 1.8 : 0;
      },
      getHeight: 0.5,
      greatCircle: true,
      updateTriggers: {
        getWidth: [selected, maxFlow],
        getSourceColor: [rampMid],
        getTargetColor: [rampLight],
      },
    }),
  ];

  return (
    <div className="map-area" style={{ gridArea: 'map' }}>
      <DeckGL
        initialViewState={INITIAL_VIEW_STATE}
        controller={true}
        layers={layers}
        style={{ position: 'absolute', inset: '0', background: '#0d1420' }}
        getCursor={({ isDragging, isHovering }) =>
          isDragging ? 'grabbing' : isHovering ? 'pointer' : 'grab'
        }
      />
      <DataBadge dataset={dataset} />
    </div>
  );
}

function DataBadge({ dataset }: { dataset: LayerDataset }) {
  return (
    <div className="data-badge">
      <strong>MVP data.</strong> {dataset.display_name.toLowerCase()} —
      freshness targets:
      {' '}prices {dataset.freshness.price}
      {' · '}production {dataset.freshness.production}
      {' · '}trade {dataset.freshness.trade}
      <br />
      Synthetic numbers; directional patterns only.
    </div>
  );
}

// --- color utils ------------------------------------------------------------

function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '');
  const n = parseInt(h, 16);
  return [(n >> 16) & 0xff, (n >> 8) & 0xff, n & 0xff];
}

function hexToRgba(hex: string, a: number): [number, number, number, number] {
  const [r, g, b] = hexToRgb(hex);
  return [r, g, b, a];
}

function lerpColor(
  a: string,
  b: string,
  t: number,
  alpha: number,
): [number, number, number, number] {
  const [ar, ag, ab] = hexToRgb(a);
  const [br, bg, bb] = hexToRgb(b);
  return [
    Math.round(ar + (br - ar) * t),
    Math.round(ag + (bg - ag) * t),
    Math.round(ab + (bb - ab) * t),
    alpha,
  ];
}
