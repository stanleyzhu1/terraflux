import { LAYERS } from '../layers/registry';
import { useAppStore } from '../app/store';

export function LeftRail() {
  const layerId = useAppStore((s) => s.layerId);
  const setLayer = useAppStore((s) => s.setLayer);

  return (
    <aside className="leftrail" style={{ gridArea: 'leftrail' }}>
      <div className="leftrail__header">Layers</div>
      {LAYERS.map((l) => {
        const active = l.id === layerId;
        const disabled = l.status !== 'ready';
        return (
          <button
            key={l.id}
            className={`layer-toggle ${active ? 'layer-toggle--active' : ''}`}
            onClick={() => !disabled && setLayer(l.id)}
            disabled={disabled}
            title={l.description}
          >
            <span
              className="layer-toggle__swatch"
              style={{ background: l.color_ramp[1] }}
            />
            {l.display_name}
            {disabled && <span className="layer-toggle__tag">Soon</span>}
          </button>
        );
      })}
      <div className="leftrail__header" style={{ marginTop: 20 }}>View</div>
      <div style={{ color: 'var(--text-muted)', fontSize: 12, padding: '4px 2px' }}>
        Flows + stocks (combined)
      </div>
    </aside>
  );
}
