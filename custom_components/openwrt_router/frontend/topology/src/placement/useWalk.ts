/**
 * useWalk — the running walk: one reading after the other while the page is
 * visible. Each request is a frame from the phone, so the router's next level
 * belongs to this place. Stops by itself after MAX_WALK_MS.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { TopologyFetchError } from '../api';
import type { Found, Overview, PlacementApi, Sample } from './placementApi';
import { placementError } from './placementModel';

export const PAUSE_MS = 1000;
export const MAX_WALK_MS = 15 * 60_000;
/** A room normally takes about ten seconds; from here on the card says why it may take longer. */
export const SLOW_MS = 25_000;

const statusOf = (err: unknown): number | null => (err instanceof TopologyFetchError ? err.status : null);

export function useWalk(api: PlacementApi, initial: Overview | null) {
  const [data, setData] = useState<Overview | null>(initial);
  const [status, setStatus] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mac, setMac] = useState<string | null>(null);
  const [walking, setWalking] = useState(false);
  const [sample, setSample] = useState<Sample | null>(null);
  /** The room being measured, null while only looking. */
  const [measuring, setMeasuring] = useState<string | null>(null);
  /** The last answer to "who has just joined?"; null before asking. */
  const [found, setFound] = useState<Found | null>(null);
  const [finding, setFinding] = useState(false);
  /** Rooms kept in this walk, newest last; null before the first walk. */
  const [kept, setKept] = useState<string[] | null>(null);
  const [slow, setSlow] = useState(false);
  const measuringRef = useRef<string | null>(null);
  const restart = useRef(true);
  const alive = useRef(true);

  const change = useCallback(async (work: () => Promise<Overview>, reason?: 'keep') => {
    try {
      const next = await work();
      if (!alive.current) return false;
      setData(next);
      setError(null);
      setStatus(null);
      return true;
    } catch (err) {
      if (!alive.current) return false;
      setStatus(statusOf(err));
      setError(placementError(statusOf(err), reason));
      return false;
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    void change(() => api.load());
    return () => { alive.current = false; };
  }, [api, change]);

  // "" = the user said: not this one.
  const device = mac === '' ? null : mac ?? data?.device ?? null;

  const find = async () => {
    setFinding(true);
    try {
      const next = await api.find();
      if (!alive.current) return;
      setFound(next);
      setError(null);
    } catch (err) {
      if (alive.current) setError(placementError(statusOf(err)));
    } finally {
      if (alive.current) setFinding(false);
    }
  };

  const finish = useCallback((room: string | null) => {
    measuringRef.current = room;
    setMeasuring(room);
  }, []);

  useEffect(() => {
    setSlow(false);
    if (measuring === null) return undefined;
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, [measuring]);

  useEffect(() => {
    if (!walking || device === null) return undefined;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const end = Date.now() + MAX_WALK_MS;
    restart.current = true;
    const step = async () => {
      if (stopped) return;
      if (Date.now() > end) { setWalking(false); finish(null); return; }
      if (!document.hidden) {
        const fresh = restart.current;
        restart.current = false;
        try {
          const next = await api.sample(device, fresh);
          if (stopped) return;
          setSample(next);
          setError(null);
          const room = measuringRef.current;
          // A tap during this request began a new room: its readings count from the next one on.
          if (room !== null && !restart.current && next.samples >= next.needed) {
            finish(null);
            if (await change(() => api.keep(device, room), 'keep')) setKept(before => [...(before ?? []), room]);
          }
        } catch (err) {
          if (stopped) return;
          if (fresh) restart.current = true;
          setSample(null);
          setError(placementError(statusOf(err)));
        }
      }
      if (!stopped) timer = setTimeout(() => void step(), PAUSE_MS);
    };
    void step();
    return () => { stopped = true; clearTimeout(timer); };
  }, [api, change, device, finish, walking]);

  return {
    data, status, error, device, walking, sample, measuring, slow, kept, found, finding,
    find: () => void find(),
    choose: (next: string) => { setSample(null); setFound(null); setMac(next); },
    forget: () => { setSample(null); setFound(null); setMac(''); void change(() => api.load()); },
    start: () => { setSample(null); setFound(null); setKept([]); setWalking(true); },
    stop: () => { setWalking(false); finish(null); },
    measure: (room: string) => { restart.current = true; finish(room); },
    near: (id: string, near: string | null) => change(() => api.near(id, near)),
    remove: (id: string | null) => change(() => api.remove(id)),
  };
}
