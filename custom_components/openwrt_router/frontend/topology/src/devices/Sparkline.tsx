/**
 * Small sparkline plus a per-device history of values the panel sees on each
 * refresh (for values without a backend history, e.g. switch throughput).
 */

import React, { useEffect, useState } from 'react';

export function Sparkline({
  values, className, width = 64, height = 16, max, label,
}: { values: number[]; className?: string; width?: number; height?: number; max?: number; label?: string }) {
  if (values.length < 2) return null;
  const top = Math.max(max ?? 0, ...values, 1e-9);
  const step = width / (values.length - 1);
  const pts = values.map((v, i) => `${(i * step).toFixed(1)},${(height - (Math.max(0, v) / top) * height).toFixed(1)}`);
  return (
    <svg
      width={width}
      height={height}
      className={['dev-spark', className].filter(Boolean).join(' ')}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <polyline points={`0,${height} ${pts.join(' ')} ${width},${height}`} className="dev-spark__area" />
      <polyline points={pts.join(' ')} className="dev-spark__line" />
    </svg>
  );
}

/** Points kept per series; the panel refreshes every few seconds. */
export const SERIES_MAX_POINTS = 60;

// Lives outside React so a remount (view switch, zoom) keeps the series.
const SERIES = new Map<string, number[]>();
const LAST_SAMPLE = new Map<string, unknown>();

/**
 * Appends `value` to the series `key` once per new `sample` (the data object
 * of one refresh) and returns the series. null values are not stored.
 */
export function useSeries(key: string, value: number | null, sample: unknown): number[] {
  const [, bump] = useState(0);
  useEffect(() => {
    if (value == null || !Number.isFinite(value)) return;
    if (LAST_SAMPLE.get(key) === sample) return; // remount: same refresh
    LAST_SAMPLE.set(key, sample);
    const s = SERIES.get(key) ?? [];
    s.push(value);
    if (s.length > SERIES_MAX_POINTS) s.splice(0, s.length - SERIES_MAX_POINTS);
    SERIES.set(key, s);
    bump(n => n + 1);
    // one point per refresh: `sample` changes only when new data arrived
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, sample]);
  return SERIES.get(key) ?? [];
}
