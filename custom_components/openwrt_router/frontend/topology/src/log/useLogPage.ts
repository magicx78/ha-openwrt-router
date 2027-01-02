/** useLogPage — loads the list: anew for every question, every minute while only the newest part is shown. */

import { useCallback, useEffect, useRef, useState } from 'react';
import type { LogApi } from './logApi';
import { allDays, fits, type Entry, type LogPage, type LogQuery } from './logModel';

export interface LogState {
  page: LogPage | null;
  entries: readonly Entry[];
  loading: boolean;
  more: boolean;
  error: unknown;
  reload: () => void;
  loadMore: () => void;
}

const EVERY_MS = 60_000;

export function useLogPage(api: LogApi, question: LogQuery & { sources?: readonly string[] }, limit: number, stamp: unknown = null): LogState {
  const [page, setPage] = useState<LogPage | null>(null);
  const [entries, setEntries] = useState<readonly Entry[]>([]);
  const [loading, setLoading] = useState(true);
  const [more, setMore] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = useRef(0);
  const older = useRef(false);
  /** Older entries are on their way: the refresh of every minute must not throw them away. */
  const busy = useRef(false);
  /** The window of the first page: older ones belong to it. */
  const asked = useRef(0);
  const key = JSON.stringify(question);
  const words = question.words;

  const reload = useCallback(() => {
    const mine = ++run.current;
    const now = Date.now();
    busy.current = false;
    setLoading(true);
    setMore(false);
    api.page(JSON.parse(key) as typeof question, now, limit).then(
      next => {
        if (mine !== run.current) return;
        asked.current = now;
        older.current = false;
        setPage(next); setEntries(next.entries.filter(e => fits(e, words))); setError(null); setLoading(false);
      },
      err => { if (mine === run.current) { setError(err); setLoading(false); } },
    );
  }, [api, key, words, limit]);

  const loadMore = useCallback(() => {
    if (!page?.nextCursor) return;
    const mine = ++run.current;
    setMore(true);
    busy.current = true;
    api.page(JSON.parse(key) as typeof question, asked.current, limit, page.nextCursor).then(
      next => {
        if (mine !== run.current) return;
        older.current = true;
        busy.current = false;
        setPage({ ...page, nextCursor: next.nextCursor, truncated: next.truncated, damagedDays: allDays([page.damagedDays, next.damagedDays]) });
        setEntries(prev => {
          const known = new Set(prev.map(e => e.id));
          return [...prev, ...next.entries.filter(e => !known.has(e.id) && fits(e, words))];
        });
        setError(null); setMore(false);
      },
      err => { if (mine === run.current) { busy.current = false; setError(err); setMore(false); } },
    );
  }, [api, key, words, limit, page]);

  useEffect(() => {
    reload();
    const timer = window.setInterval(() => {
      if (!older.current && !busy.current && document.visibilityState === 'visible') reload();
    }, EVERY_MS);
    return () => { run.current += 1; window.clearInterval(timer); };
  }, [reload, stamp]);

  return { page, entries, loading, more, error, reload, loadMore };
}

/** What is typed, once nothing was typed for a moment. */
export function useSettled(value: string, ms = 400): string {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
