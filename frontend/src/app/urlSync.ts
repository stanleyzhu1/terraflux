/**
 * URL <-> store sync. Encodes `layerId`, `date`, and `selectedCountry` in
 * query params so that any view is shareable by copy-pasting the URL.
 *
 * On load: read URL, hydrate store.
 * On store change: write URL (replaceState, no history spam).
 */

import type { AppState } from './store';
import { LAYERS, DEFAULT_LAYER_ID } from '../layers/registry';
import { DEFAULT_DATE } from './store';

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;
const ISO3_RE = /^[A-Z]{3}$/;

export interface UrlState {
  layerId: string;
  date: string;
  selectedCountry: string | null;
}

export function parseUrlState(search: string): UrlState {
  const p = new URLSearchParams(search);
  const rawLayer = p.get('layer');
  const layerId = rawLayer && LAYERS.some((l) => l.id === rawLayer) ? rawLayer : DEFAULT_LAYER_ID;

  const rawDate = p.get('date');
  const date = rawDate && MONTH_RE.test(rawDate) ? rawDate : DEFAULT_DATE;

  const rawCountry = p.get('country');
  const selectedCountry = rawCountry && ISO3_RE.test(rawCountry) ? rawCountry : null;

  return { layerId, date, selectedCountry };
}

export function buildUrlSearch(state: UrlState): string {
  const p = new URLSearchParams();
  if (state.layerId && state.layerId !== DEFAULT_LAYER_ID) p.set('layer', state.layerId);
  if (state.date && state.date !== DEFAULT_DATE) p.set('date', state.date);
  if (state.selectedCountry) p.set('country', state.selectedCountry);
  const s = p.toString();
  return s ? `?${s}` : '';
}

export function pickUrlState(s: AppState): UrlState {
  return { layerId: s.layerId, date: s.date, selectedCountry: s.selectedCountry };
}

export function applyToLocation(state: UrlState): void {
  const search = buildUrlSearch(state);
  const next = `${window.location.pathname}${search}${window.location.hash}`;
  if (next !== `${window.location.pathname}${window.location.search}${window.location.hash}`) {
    window.history.replaceState(null, '', next);
  }
}
