/** useFirewall.ts — loads the firewall, asks for previews and follows a running change (both views). */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { FirewallApi, FirewallData, FirewallStatus, Op, Preview, Role } from './firewallApi';
import { errorText } from './firewallModel';

const BUSY_MS = 2_000;

/** A change the person asked for: what, on which routers. */
export interface Request {
  title: string;
  /** The same for the list of changes, where the title does not read well. */
  done?: string;
  routers: string[];
  ops: Op[];
}

export interface Firewall {
  api: FirewallApi;
  data: FirewallData | null;
  error: string | null;
  busy: boolean;
  /** The change waiting for an answer: allowed, previewed. */
  request: Request | null;
  preview: Preview | null;
  /** Clock of Home Assistant minus the clock here, in seconds. */
  offset: number;
  refresh: () => void;
  ask: (request: Request) => void;
  cancel: () => void;
  allow: (enabled: boolean) => void;
  setRole: (zone: string, role: Role | null) => void;
  start: () => void;
  decide: (keep: boolean) => void;
  undo: () => void;
  dismiss: () => void;
}

export function useFirewall(api: FirewallApi, initial: FirewallData | null = null): Firewall {
  const [data, setData] = useState<FirewallData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [request, setRequest] = useState<Request | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [offset, setOffset] = useState(0);
  const alive = useRef(true);
  // An answer to an older question must not replace a newer one.
  const turn = useRef(0);

  const taken = useCallback((status: FirewallStatus) => {
    setOffset(status.now - Date.now() / 1000);
    setData(old => (old ? { ...old, ...status } : old));
  }, []);

  /**
   * One request at a time; its error is shown, the last state stays. `write`: the
   * request changes something, so no answer (502, 504, connection lost) means
   * "not confirmed yet", never "failed".
   */
  const run = useCallback(async <T,>(work: () => Promise<T>, done: (answer: T) => void, write = false) => {
    const mine = ++turn.current;
    setBusy(true);
    try {
      const answer = await work();
      if (!alive.current || mine !== turn.current) return;
      setError(null);
      done(answer);
    } catch (err) {
      if (alive.current && mine === turn.current) setError(write && isUnconfirmed(err) ? UNCONFIRMED_TEXT : errorText(err));
    } finally {
      if (alive.current && mine === turn.current) setBusy(false);
    }
  }, []);

  const loaded = useCallback((next: FirewallData) => {
    setOffset(next.now - Date.now() / 1000);
    setData(next);
  }, []);

  useEffect(() => {
    alive.current = true;
    void run(() => api.load(), loaded);
    return () => { alive.current = false; };
  }, [api, run, loaded]);

  const running = data?.run?.state === 'running';
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => {
      const mine = turn.current;
      api.status().then(status => {
        if (!alive.current || mine !== turn.current) return;
        setError(null);
        taken(status);
      }, () => { if (alive.current && mine === turn.current) setError('Home Assistant antwortet gerade nicht. Ohne „Behalten“ gelten bald wieder die alten Regeln.'); });
    }, BUSY_MS);
    return () => clearInterval(timer);
  }, [api, running, taken]);

  // A change that has just ended: the rules may be different, read them again.
  const ran = useRef(false);
  useEffect(() => {
    if (ran.current && !running) void run(() => api.load(), loaded);
    ran.current = running;
  }, [api, running, run, loaded]);

  const look = useCallback((next: Request) => {
    void run(() => api.preview(next.routers, next.ops), setPreview);
  }, [api, run]);

  const cancel = useCallback(() => { turn.current += 1; setBusy(false); setRequest(null); setPreview(null); setError(null); }, []);
  const enabled = data?.enabled === true;

  return {
    api, data, error, busy, request, preview, offset, cancel,
    refresh: useCallback(() => void run(() => api.load(true), loaded), [api, run, loaded]),
    ask: useCallback((next: Request) => {
      setError(null);
      setPreview(null);
      setRequest(next);
      if (enabled) look(next);
    }, [enabled, look]),
    allow: useCallback((on: boolean) => void run(() => api.settings({ enabled: on }), next => {
      loaded(next);
      if (on && request) look(request);
    }, true), [api, run, loaded, look, request]),
    setRole: useCallback((zone, role) => void run(() => api.settings({ roles: { [zone]: role } }), loaded, true), [api, run, loaded]),
    start: useCallback(() => {
      if (preview?.token) void run(() => api.apply(preview.token!, (request?.done ?? request?.title ?? '').replace(/\?$/, '')), status => { taken(status); setRequest(null); setPreview(null); }, true);
    }, [api, run, taken, preview, request]),
    decide: useCallback((keep: boolean) => {
      const id = data?.run?.id;
      if (id) void run(() => api.decide(id, keep), taken, true);
    }, [api, run, taken, data?.run?.id]),
    undo: useCallback(() => void run(() => api.undo(), taken, true), [api, run, taken]),
    dismiss: useCallback(() => void run(() => api.dismiss(), taken, true), [api, run, taken]),
  };
}
