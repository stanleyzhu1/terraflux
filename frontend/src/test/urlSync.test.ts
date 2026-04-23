import { describe, it, expect } from 'vitest';
import { parseUrlState, buildUrlSearch } from '../app/urlSync';
import { DEFAULT_DATE } from '../app/store';
import { DEFAULT_LAYER_ID } from '../layers/registry';

describe('URL ↔ state round-trip', () => {
  it('parses defaults from empty search', () => {
    const s = parseUrlState('');
    expect(s.layerId).toBe(DEFAULT_LAYER_ID);
    expect(s.date).toBe(DEFAULT_DATE);
    expect(s.selectedCountry).toBeNull();
  });

  it('omits defaults when building', () => {
    expect(buildUrlSearch({ layerId: DEFAULT_LAYER_ID, date: DEFAULT_DATE, selectedCountry: null })).toBe('');
  });

  it('round-trips a non-default state', () => {
    const s = { layerId: 'crude_oil', date: '2022-03', selectedCountry: 'DEU' };
    const search = buildUrlSearch(s);
    const parsed = parseUrlState(search);
    expect(parsed.date).toBe('2022-03');
    expect(parsed.selectedCountry).toBe('DEU');
  });

  it('rejects malformed date and country', () => {
    const s = parseUrlState('?date=2022-99&country=deutschland');
    expect(s.date).toBe(DEFAULT_DATE);
    expect(s.selectedCountry).toBeNull();
  });

  it('rejects unknown layer id', () => {
    const s = parseUrlState('?layer=hydrogen');
    expect(s.layerId).toBe(DEFAULT_LAYER_ID);
  });

  it('accepts a valid 2-digit-month date', () => {
    expect(parseUrlState('?date=2015-12').date).toBe('2015-12');
  });
});
