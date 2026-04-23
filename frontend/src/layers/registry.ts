/**
 * Layer registry — frontend mirror of the layer-manifest pattern from the
 * system design spec (section 6.1). One concrete layer (crude oil) is wired
 * end-to-end; electricity and gold are registered so the UI renders them as
 * "coming soon" without hard-coding placeholders in the rail component.
 */

export type LayerStatus = 'ready' | 'coming_soon';

export interface LayerManifest {
  id: string;
  display_name: string;
  status: LayerStatus;
  color_ramp: [string, string, string]; // light → mid → dark
  data_url?: string;                     // relative to /public
  price_label?: string;
  description: string;
}

export const LAYERS: LayerManifest[] = [
  {
    id: 'crude_oil',
    display_name: 'Crude Oil',
    status: 'ready',
    color_ramp: ['#FAC775', '#EF9F27', '#BA7517'],
    data_url: '/data/crude_oil.json',
    price_label: 'Brent',
    description: 'Production, bilateral trade, and spot price.',
  },
  {
    id: 'electricity',
    display_name: 'Electricity',
    status: 'coming_soon',
    color_ramp: ['#9FD4F5', '#2EA3E0', '#125E8A'],
    description: 'Generation mix and cross-border flows (ENTSO-E / EIA-930).',
  },
  {
    id: 'gold',
    display_name: 'Gold',
    status: 'coming_soon',
    color_ramp: ['#F3E0A3', '#D4AC33', '#8C6A13'],
    description: 'Central-bank reserves and LBMA fix price.',
  },
];

export const DEFAULT_LAYER_ID = 'crude_oil';

export function getLayer(id: string): LayerManifest | undefined {
  return LAYERS.find((l) => l.id === id);
}
