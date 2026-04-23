import { useAppStore } from './store';
import type { LayerDataset } from '../data/types';
import { getLayer } from '../layers/registry';

interface Props {
  dataset: LayerDataset | null;
  price: number | null;
}

export function TopBar({ dataset, price }: Props) {
  const layerId = useAppStore((s) => s.layerId);
  const manifest = getLayer(layerId);

  return (
    <header className="topbar" style={{ gridArea: 'topbar' }}>
      <span className="topbar__brand">TerraFlux</span>
      <span className="topbar__tagline">atlas of global resource flows</span>
      <div className="topbar__freshness">
        {dataset ? (
          <>Layer: <span style={{ color: 'var(--text-secondary)' }}>{manifest?.display_name}</span></>
        ) : 'Loading...'}
      </div>
      {dataset && price !== null && (
        <div className="topbar__price">
          {dataset.price_label}
          <span className="topbar__price-value">${price.toFixed(2)}</span>
          <span style={{ color: 'var(--text-muted)' }}>/bbl</span>
        </div>
      )}
    </header>
  );
}
