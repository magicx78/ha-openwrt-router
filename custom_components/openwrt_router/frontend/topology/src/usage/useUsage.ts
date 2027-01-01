import { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import { TopologyFetchError } from '../api';
import type { UsageApi, UsageData } from './usageApi';

const REFRESH_MS = 60_000;

export function usageError(err: unknown): string {
  const status = err instanceof TopologyFetchError ? err.status : null;
  if (status === 403) return 'Die Internet-Nutzung dürfen nur Administratoren sehen.';
  if (status === 404) return 'Die Internet-Nutzung gibt es erst nach einem Neustart von Home Assistant.';
  return 'Die Internet-Nutzung lässt sich gerade nicht laden.';
}

/** Loads the usage once a minute while the page is visible. */
export function useUsage(api: UsageApi, initial: UsageData | null = null) {
  const [data, setData] = useState<UsageData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const alive = useRef(true);
  // an answer asked before a change must not undo it
  const order = useReadOrder();

  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.load();
      if (!alive.current || !turn.take()) return;
      setData(next);
      setError(null);
    } catch (err) {
      if (alive.current && !turn.overtaken()) setError(usageError(err));
    }
  }, [api, order]);

  useEffect(() => {
    alive.current = true;
    const visible = () => { if (document.visibilityState === 'visible') void load(); };
    void load();
    const timer = setInterval(visible, REFRESH_MS);
    document.addEventListener('visibilitychange', visible);
    return () => {
      alive.current = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [load]);

  const enable = useCallback(async () => {
    setSaving(true);
    try {
      const next = await api.enable();
      if (alive.current) {
        setData(next);
        setError(null);
      }
    } catch {
      if (alive.current) setError('Das Einschalten hat nicht geklappt.');
    } finally {
      order.written();
      if (alive.current) setSaving(false);
    }
  }, [api, order]);

  return { data, error, reload: load, enable, saving };
}
