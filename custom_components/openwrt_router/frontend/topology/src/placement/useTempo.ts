/** useTempo — times the way to Home Assistant again and again while the walk runs. */

import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import type { PlacementApi } from './placementApi';
import { MIN_BYTES, TEMPO_WINDOW_MS, loadTempoOn, nextSize, probe, saveTempoOn, type TempoPoint } from './tempo';

/** Rest between two rounds: the walk must not keep the Wi-Fi busy. */
const REST_MS = 2000;
/** Kept a little longer than shown: a room may take up to 45 seconds. */
const KEEP_MS = 2 * TEMPO_WINDOW_MS;

/**
 * `ready` = a router hears this phone right now. Without that nothing is
 * timed: it would be the mobile network, at the user's cost.
 */
export function useTempo(api: PlacementApi, running: boolean, ready: boolean, latest: MutableRefObject<TempoPoint[]>) {
  const [on, setOn] = useState(() => loadTempoOn());
  const [points, setPoints] = useState<TempoPoint[]>([]);
  const readyRef = useRef(ready);
  readyRef.current = ready;

  useEffect(() => {
    if (!running || !on) return undefined;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let size = MIN_BYTES;
    latest.current = [];
    setPoints([]);
    const step = async () => {
      if (stopped) return;
      if (readyRef.current && !document.hidden) {
        const point = await probe(api, size);
        if (stopped) return;
        size = nextSize(point.speed, size);
        latest.current = [...latest.current.filter(p => point.at - p.at <= KEEP_MS), point];
        setPoints(latest.current);
      }
      timer = setTimeout(() => void step(), REST_MS);
    };
    void step();
    return () => { stopped = true; clearTimeout(timer); };
  }, [api, latest, on, running]);

  return {
    on, points,
    toggle: (next: boolean) => { saveTempoOn(next); setOn(next); if (!next) { latest.current = []; setPoints([]); } },
  };
}
