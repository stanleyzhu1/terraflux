import { create } from 'zustand';
import { DEFAULT_LAYER_ID } from '../layers/registry';
import type { Iso3, MonthKey } from '../data/types';

export interface AppState {
  layerId: string;
  date: MonthKey;
  selectedCountry: Iso3 | null;
  playing: boolean;

  setLayer: (id: string) => void;
  setDate: (d: MonthKey) => void;
  selectCountry: (iso3: Iso3 | null) => void;
  togglePlay: () => void;
  hydrate: (partial: Partial<AppState>) => void;
}

export const DEFAULT_DATE: MonthKey = '2023-06';

export const useAppStore = create<AppState>((set) => ({
  layerId: DEFAULT_LAYER_ID,
  date: DEFAULT_DATE,
  selectedCountry: null,
  playing: false,

  setLayer: (layerId) => set({ layerId }),
  setDate: (date) => set({ date }),
  selectCountry: (selectedCountry) => set({ selectedCountry }),
  togglePlay: () => set((s) => ({ playing: !s.playing })),
  hydrate: (partial) => set(partial),
}));
