import { useMemo } from 'react';

interface Props {
  values: number[];
  color?: string;
  height?: number;
}

/** Minimal SVG sparkline. No deps. */
export function Sparkline({ values, color = '#EF9F27', height = 40 }: Props) {
  const path = useMemo(() => {
    if (values.length === 0) return '';
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const w = 300;
    const h = height;
    const stepX = w / Math.max(1, values.length - 1);
    return values
      .map((v, i) => {
        const x = i * stepX;
        const y = h - ((v - min) / span) * (h - 4) - 2;
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  }, [values, height]);

  return (
    <svg className="sparkline" viewBox={`0 0 300 ${height}`} preserveAspectRatio="none">
      <path d={path} fill="none" stroke={color} strokeWidth={1.5} />
    </svg>
  );
}
