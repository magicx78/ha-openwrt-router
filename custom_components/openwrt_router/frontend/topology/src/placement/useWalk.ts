/**
 * useWalk — the running walk: one reading after the other while the page is
 * visible. Each request is a frame from the phone, so the router's next level
 * belongs to this place. A room without steady Wi-Fi is a result as well: it is
 * kept after GIVE_UP_MS, if need be once the phone is connected again.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import { TopologyFetchError } from '../api';
import type { Found, Overview, PlacementApi, Sample, Tempo } from './placementApi';
import { addressError, placementError } from './placementModel';
import { MAX_WALK_MS, loadWalk, saveWalk } from './walkStore';

export const PAUSE_MS = 1000;
/** A room normally takes about ten seconds; from here on the card says why it may take longer. */
export const SLOW_MS = 25_000;
/** Time with the page visible, without enough readings of one router. */
export const GIVE_UP_MS = 45_000;

const statusOf = (err: unknown): number | null => (err instanceof TopologyFetchError ? err.status : null);
/** Nobody answered, as opposed to a refusal: worth another try. */
const unanswered = (status: number | null): boolean => status === null || status >= 500;

export function useWalk(api: PlacementApi, initial: Overview | null, tempoSince: (since: number) => Tempo | undefined) {
  const [before] = useState(() => loadWalk());
  const [data, setData] = useState<Overview | null>(initial);
  const [status, setStatus] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mac, setMac] = useState<string | null>(before?.mac ?? null);
  const [walking, setWalking] = useState(before !== null);
  const [sample, setSample] = useState<Sample | null>(null);
  /** The room being measured, null while only looking. */
  const [measuring, setMeasuring] = useState<string | null>(before?.room ?? null);
  /** Rooms without steady Wi-Fi, still to be told to Home Assistant. */
  const [pending, setPending] = useState<string[]>(before?.pending ?? []);
  /** The last answer to "who has just joined?"; null before asking. */
  const [found, setFound] = useState<Found | null>(null);
  const [finding, setFinding] = useState(false);
  /** Rooms kept in this walk, newest last; null before the first walk. */
  const [kept, setKept] = useState<string[] | null>(before?.kept ?? null);
  const [slow, setSlow] = useState(false);
  const measuringRef = useRef<string | null>(measuring);
  const pendingRef = useRef<string[]>(pending);
  const spent = useRef(0);
  /** Since when the present room is measured. */
  const since = useRef(Date.now());
  const tempoRef = useRef(tempoSince);
  tempoRef.current = tempoSince;
  const until = useRef(before?.until ?? 0);
  const restart = useRef(true);
  const alive = useRef(true);
  const writing = useRef(false);

  // an answer asked before a change must not undo it
  const order = useReadOrder();
  const change = useCallback(async (work: () => Promise<Overview>, reason?: 'keep' | 'load') => {
    const turn = reason === 'load' ? order.ask() : null;
    try {
      const next = await work().finally(() => { if (!turn) order.written(); });
      if (!alive.current || (turn && !turn.take())) return false;
      setData(next);
      setError(null);
      setStatus(null);
      return true;
    } catch (err) {
      if (!alive.current || turn?.overtaken()) return false;
      setStatus(statusOf(err));
      setError(placementError(statusOf(err), reason === 'load' ? undefined : reason));
      return false;
    }
  }, [order]);

  /** A change of the list: a second tap while the first is on its way does nothing. */
  const write = useCallback(async (work: () => Promise<Overview>) => {
    if (writing.current) return false;
    writing.current = true;
    try {
      return await change(work);
    } finally {
      writing.current = false;
    }
  }, [change]);

  useEffect(() => {
    alive.current = true;
    void change(() => api.load(), 'load');
    return () => { alive.current = false; };
  }, [api, change]);

  // After a reload without Wi-Fi the card has nothing to show yet: ask again.
  const empty = data === null && walking && status !== 403;
  useEffect(() => {
    if (!empty) return undefined;
    const timer = setInterval(() => void change(() => api.load(), 'load'), 5000);
    return () => clearInterval(timer);
  }, [api, change, empty]);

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

  /** The phone by the address its own settings show; an error stays at the field. */
  const enter = async (address: string): Promise<string | null> => {
    try {
      const { mac: next } = await api.address(address);
      if (alive.current) { setSample(null); setFound(null); setMac(next); setError(null); }
      return null;
    } catch (err) {
      return addressError(statusOf(err));
    }
  };

  const finish = useCallback((room: string | null) => {
    spent.current = 0;
    since.current = Date.now();
    measuringRef.current = room;
    setMeasuring(room);
    setSlow(false);
  }, []);

  const wait = useCallback((rooms: string[]) => {
    pendingRef.current = rooms;
    setPending(rooms);
  }, []);

  const keptRoom = useCallback((room: string) => {
    until.current = Date.now() + MAX_WALK_MS;
    setKept(list => [...(list ?? []), room]);
  }, []);

  useEffect(() => {
    saveWalk(walking ? { mac: device, until: until.current, room: measuring, pending, kept: kept ?? [] } : null);
  }, [device, kept, measuring, pending, walking]);

  const waiting = pending.length > 0;
  useEffect(() => {
    if ((!walking && !waiting) || device === null) return undefined;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let last = Date.now();
    restart.current = true;

    /** Tells Home Assistant about the first waiting room; false = no answer. */
    const tell = async (): Promise<boolean> => {
      const room = pendingRef.current[0];
      if (room === undefined) return true;
      try {
        const next = await api.unsteady(device, room);
        order.written();
        if (!alive.current) return false;
        setData(next);
        setError(null);
        keptRoom(room);
      } catch (err) {
        if (!alive.current || unanswered(statusOf(err))) return false;
        setError(placementError(statusOf(err)));
      }
      // By name: when the walk is ended meanwhile, a second request may tell the same room.
      wait(pendingRef.current.filter(r => r !== room));
      return true;
    };

    const measure = async () => {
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
          const tempo = tempoRef.current(since.current);
          finish(null);
          if (await change(() => api.keep(device, room, tempo), 'keep')) keptRoom(room);
        }
      } catch (err) {
        if (stopped) return;
        if (fresh) restart.current = true;
        setSample(null);
        // While a room is measured, no answer is what the measurement is about.
        setError(measuringRef.current !== null && unanswered(statusOf(err)) ? null : placementError(statusOf(err)));
      }
    };

    const step = async () => {
      if (stopped) return;
      if (walking && Date.now() > until.current) { setWalking(false); finish(null); return; }
      if (document.hidden) {
        last = Date.now();
      } else {
        // First the waiting rooms: readings of this place must not mix with theirs.
        const told = await tell();
        if (stopped) return;
        if (walking && told) await measure();
        if (stopped) return;
        const now = Date.now();
        const room = measuringRef.current;
        if (room !== null && !document.hidden) {
          spent.current += now - last;
          if (spent.current >= SLOW_MS) setSlow(true);
          if (spent.current >= GIVE_UP_MS) {
            finish(null);
            wait([...pendingRef.current, room]);
          }
        }
        last = now;
      }
      if (!stopped) timer = setTimeout(() => void step(), PAUSE_MS);
    };
    void step();
    return () => { stopped = true; clearTimeout(timer); };
  }, [api, change, device, finish, keptRoom, order, wait, waiting, walking]);

  return {
    data, status, error, device, walking, sample, measuring, slow, kept, pending, found, finding,
    enter,
    find: () => void find(),
    choose: (next: string) => { setSample(null); setFound(null); setMac(next); },
    forget: () => { setSample(null); setFound(null); setMac(''); void change(() => api.load(), 'load'); },
    start: () => {
      until.current = Date.now() + MAX_WALK_MS;
      setSample(null);
      setFound(null);
      setKept([]);
      setWalking(true);
    },
    stop: () => { setWalking(false); finish(null); },
    measure: (room: string) => { until.current = Date.now() + MAX_WALK_MS; restart.current = true; finish(room); },
    near: (id: string, near: string | null) => write(() => api.near(id, near)),
    remove: (id: string | null) => write(() => api.remove(id)),
  };
}
