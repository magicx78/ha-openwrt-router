import { useCallback, useEffect, useRef, useState } from 'react';
import { onUndone } from '../changes/changeApi';
import { TopologyFetchError } from '../api';
import type { OpeningsApi, OpeningsData } from './openingsApi';
import { openingsError } from './openingsModel';

/** Loads once when shown and on request: every new read asks the router, so there is no timer. */
export function useOpenings(api: OpeningsApi, initial: OpeningsData | null = null) {
  const [data, setData] = useState<OpeningsData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);

  const load = useCallback(async (refresh: boolean) => {
    setBusy(true);
    try {
      const next = await api.load(refresh);
      if (!alive.current) return;
      setData(next);
      setError(null);
    } catch (err) {
      if (alive.current) setError(openingsError(err instanceof TopologyFetchError ? err.status : null));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [api]);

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
