import { useEffect, useMemo } from 'react';
import { useAppStore } from '../app/store';
import { addMonths, clampDate, indexOfDate, monthBounds } from '../data/queries';
import type { LayerDataset } from '../data/types';

interface Props {
  dataset: LayerDataset;
}

export function Timeline({ dataset }: Props) {
  const date = useAppStore((s) => s.date);
  const setDate = useAppStore((s) => s.setDate);
  const playing = useAppStore((s) => s.playing);
  const togglePlay = useAppStore((s) => s.togglePlay);

  const bounds = useMemo(() => monthBounds(dataset), [dataset]);
  const idx = indexOfDate(bounds.all, date);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      const current = useAppStore.getState().date;
      const next = addMonths(current, 1);
      if (next > bounds.end) {
        useAppStore.getState().togglePlay();
        return;
      }
      useAppStore.getState().setDate(clampDate(next, bounds));
    }, 600);
    return () => window.clearInterval(id);
  }, [playing, bounds]);

  return (
    <footer className="timeline" style={{ gridArea: 'timeline' }}>
      <div className="timeline__row">
        <button className="timeline__play" onClick={togglePlay}>
          {playing ? '⏸ Pause' : '▶ Play'}
        </button>
        <div className="timeline__date">{date}</div>
        <div className="timeline__scrubber">
          <input
            type="range"
            min={0}
            max={bounds.all.length - 1}
            value={idx}
            onChange={(e) => setDate(bounds.all[Number(e.target.value)])}
          />
        </div>
      </div>
      <div className="timeline__labels">
        <span>{bounds.start}</span>
        <span>Monthly · scrub or ▶ to animate</span>
        <span>{bounds.end}</span>
      </div>
    </footer>
  );
}
