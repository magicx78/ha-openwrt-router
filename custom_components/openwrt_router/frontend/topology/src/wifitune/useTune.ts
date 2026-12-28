import { useCallback, useEffect, useRef, useState } from 'react';
import { TopologyFetchError } from '../api';
import type { TuneApi, TuneData } from './tuneModel';
import { tuneError } from './tuneModel';

const REFRESH_MS = 60_000;
const SCAN_REFRESH_MS = 10_000;

/** Loads the tuning, reloads every minute (every 10 s while a scan runs). */
export function useTune(api: TuneApi, initial: TuneData | null = null) {
  const [data, setData] = useState<TuneData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const alive = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await api.load();
      if (!alive.current) return;
      setData(next);
      setError(null);
      setStatus(null);
    } catch (err) {
      if (!alive.current) return;
      const code = err instanceof TopologyFetchError ? err.status : null;
      setStatus(code);
      setError(tuneError(code));
    }
  }, [api]);

  const running = data?.neighbours.scan.running === true || data?.automation.state === 'running';
  useEffect(() => {
    alive.current = true;
    void load();
    const timer = setInterval(() => void load(), running ? SCAN_REFRESH_MS : REFRESH_MS);
    return () => { alive.current = false; clearInterval(timer); };
  }, [load, running]);

  const scan = useCallback(async () => {
    setBusy(true);
    try {
      await api.scan();
      await load();
    } catch (err) {
      if (alive.current) setError(tuneError(err instanceof TopologyFetchError ? err.status : null));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [api, load]);

  const act = useCallback(async (call: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await call();
      await load();
    } catch (err) {
      if (alive.current) setError(tuneError(err instanceof TopologyFetchError ? err.status : null));
    } finally {
      if (alive.current) setBusy(false);
    }
  }, [load]);
  const setAuto = useCallback((on: boolean) => act(() => api.setAuto(on)), [act, api]);
  const setNarrow = useCallback((on: boolean) => act(() => api.setNarrow(on)), [act, api]);
  const runAuto = useCallback(() => act(() => api.runAuto()), [act, api]);

  return { data, error, status, busy, reload: load, scan, setAuto, setNarrow, runAuto };
}
