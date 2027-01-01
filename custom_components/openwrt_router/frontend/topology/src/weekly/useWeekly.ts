import { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import { TopologyFetchError } from '../api';
import type { WeeklyApi, WeeklyData } from './weeklyApi';
import { allWeeks, defaultWeek } from './weeklyModel';

const REFRESH_MS = 5 * 60_000;

export function weeklyError(err: unknown): string {
  const status = err instanceof TopologyFetchError ? err.status : null;
  if (status === 403) return 'Den Wochenbericht dürfen nur Administratoren sehen.';
  if (status === 404) return 'Den Wochenbericht gibt es erst nach einem Neustart von Home Assistant.';
  if (status === 503) return 'Der Wochenbericht startet noch. Bitte gleich noch einmal versuchen.';
  return 'Der Wochenbericht lässt sich gerade nicht laden.';
}

/** Loads the report, keeps the chosen week and the notification switch. */
export function useWeekly(api: WeeklyApi, initial: WeeklyData | null = null) {
  const [data, setData] = useState<WeeklyData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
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
      if (alive.current && !turn.overtaken()) setError(weeklyError(err));
    }
  }, [api, order]);

  useEffect(() => {
    alive.current = true;
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => { alive.current = false; clearInterval(timer); };
  }, [load]);

  const setNotify = useCallback(async (on: boolean) => {
    setSaving(true);
    try {
      const { notify } = await api.setNotify(on);
      if (alive.current) {
        setData(d => d && { ...d, settings: { notify } });
        setError(null);
      }
    } catch {
      if (alive.current) setError('Die Einstellung wurde nicht gespeichert.');
    } finally {
      order.written();
      if (alive.current) setSaving(false);
    }
  }, [api, order]);

  const weeks = data ? allWeeks(data) : [];
  const report = data ? weeks.find(w => w.start === chosen) ?? weeks.find(w => w.start === defaultWeek(data)) ?? null : null;
  return { data, error, weeks, report, choose: setChosen, reload: load, setNotify, saving };
}
