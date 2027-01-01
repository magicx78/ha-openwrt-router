/**
 * useDhcp.ts — one state for all DHCP parts on the page, and the way from a
 * tap to a change: look first, then do. The routers are asked by the backend,
 * at most every few minutes.
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { DhcpApi, DhcpChange, DhcpPreview, DhcpState } from './dhcpApi';
import { errorText } from './dhcpModel';

const IDLE_MS = 300_000;
const BUSY_MS = 2_000;

class Shared {
  state: DhcpState | null = null;
  offline = false;
  private readonly listeners = new Set<() => void>();
  private timer: ReturnType<typeof setTimeout> | undefined;
  /** An answer that was asked for before a change must not undo it. */
  private turn = 0;

  constructor(private readonly api: DhcpApi) {}

  join(listener: () => void): () => void {
    this.listeners.add(listener);
    if (this.listeners.size === 1) void this.load();
    return () => {
      this.listeners.delete(listener);
      if (this.listeners.size === 0) clearTimeout(this.timer);
    };
  }

  accept(state: DhcpState) {
    this.turn += 1;
    this.state = state;
    this.offline = false;
    this.tell();
  }

  async load(refresh = false): Promise<void> {
    const mine = this.turn;
    try {
      const next = await this.api.load(refresh);
      if (mine === this.turn) this.accept(next);
    } catch {
      this.offline = true;
      this.tell();
    }
  }

  private tell() {
    clearTimeout(this.timer);
    if (this.listeners.size === 0) return;
    this.timer = setTimeout(() => void this.load(), this.state?.run?.state === 'running' ? BUSY_MS : IDLE_MS);
    this.listeners.forEach(l => l());
  }
}

const shared = new WeakMap<DhcpApi, Shared>();

function sharedOf(api: DhcpApi): Shared {
  let found = shared.get(api);
  if (!found) shared.set(api, found = new Shared(api));
  return found;
}

export interface Asking {
  change: DhcpChange;
  preview: DhcpPreview;
  /** Where on the page it was asked. */
  at: string;
}

export interface Dhcp {
  state: DhcpState | null;
  offline: boolean;
  /** A request is on its way. */
  busy: boolean;
  /** Nothing can be started right now (locked, off, or something runs). */
  locked: boolean;
  asking: Asking | null;
  error: { at: string; text: string } | null;
  /** Look at a change; ``quick``: do it at once when there is nothing to warn about. */
  propose(at: string, change: DhcpChange, quick?: boolean): Promise<void>;
  confirm(confirmed: boolean): Promise<void>;
  cancel(): void;
  /** Any other request that answers with the new state. */
  send(at: string, request: (api: DhcpApi) => Promise<DhcpState>): Promise<void>;
  refresh(): Promise<void>;
}

export function useDhcp(api: DhcpApi, initial: DhcpState | null = null): Dhcp {
  const store = sharedOf(api);
  const [, render] = useState(0);
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [error, setError] = useState<Dhcp['error']>(null);
  const alive = useRef(true);
  const admin = api.isAdmin();

  useEffect(() => {
    alive.current = true;
    const leave = admin ? store.join(() => render(n => n + 1)) : () => undefined;
    return () => { alive.current = false; leave(); };
  }, [store, admin]);

  const state = store.state ?? initial;
  const allowed = state !== null && state.released && state.enabled;
  const locked = !allowed || state?.run?.state === 'running';

  const guarded = useCallback(async (at: string, work: () => Promise<void>, sent: () => boolean = () => true) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      // `sent`: a change was on its way; without an answer (502, 504, connection lost) it may have arrived
      if (alive.current) setError({ at, text: sent() && isUnconfirmed(err) ? UNCONFIRMED_TEXT : errorText(err) });
    } finally {
      if (alive.current) setBusy(false);
    }
  }, []);

  const send: Dhcp['send'] = (at, request) => guarded(at, async () => store.accept(await request(api)));

  return {
    state, offline: store.offline, busy, locked, asking, error, send,
    propose: (at, change, quick = false) => {
      setAsking(null);
      let changing = false;
      return guarded(at, async () => {
        const preview = await api.preview(change);
        if (quick && !locked && !preview.locked && !preview.confirm && preview.warnings.length === 0) {
          changing = true;
          store.accept(await api.change(change, preview.hash, false));
        } else if (alive.current) {
          setAsking({ change, preview, at });
        }
      }, () => changing);
    },
    confirm: async confirmed => {
      if (!asking) return;
      await guarded(asking.at, async () => {
        store.accept(await api.change(asking.change, asking.preview.hash, confirmed));
        if (alive.current) setAsking(null);
      });
    },
    cancel: () => { setAsking(null); setError(null); },
    refresh: () => guarded('page', () => store.load(true), () => false),
  };
}
