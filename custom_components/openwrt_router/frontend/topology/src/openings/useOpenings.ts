import { useCallback, useEffect, useRef, useState } from 'react';
import { onUndone } from '../changes/changeApi';
import { useReadOrder } from '../brand/useLatestRead';
import { TopologyFetchError } from '../api';
import type { OpeningsApi, OpeningsData } from './openingsApi';
import { openingsError } from './openingsModel';

/** Loads once when shown and on request: every new read asks the router, so there is no timer. */
export function useOpenings(api: OpeningsApi, initial: OpeningsData | null = null) {
  const [data, setData] = useState<OpeningsData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);
  // reloaded after a change: the answer asked before it must not come last
  const order = useReadOrder();

  const load = useCallback(async (refresh: boolean) => {
    setBusy(true);
    const turn = order.ask();
    try {
      const next = await api.load(refresh);
      if (!alive.current || !turn.take()) return;
      setData(next);
      setError(null);
    } catch (err) {
      if (alive.current && !turn.overtaken()) setError(openingsError(err instanceof TopologyFetchError ? err.status : null));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [api, order]);

  useEffect(() => {
    alive.current = true;
    void load(false);
    const quiet = onUndone(() => void load(false));
    return () => { alive.current = false; quiet(); };
  }, [load]);

  const refresh = useCallback(() => void load(true), [load]);
  const reload = useCallback(() => void load(false), [load]);
  return { data, error, busy, refresh, reload };
}
