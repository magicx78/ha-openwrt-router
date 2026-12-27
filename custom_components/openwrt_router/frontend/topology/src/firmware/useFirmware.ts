import { useCallback, useEffect, useRef, useState } from 'react';
import type { FirmwareApi, FirmwareState } from './firmwareApi';
import { errorText, isBusy } from './firmwareModel';

const IDLE_MS = 60_000;
const BUSY_MS = 3_000;

/** Loads the state (often while something runs) and sends the actions. */
export function useFirmware(api: FirmwareApi, initial: FirmwareState | null = null) {
  const [state, setState] = useState<FirmwareState | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const alive = useRef(true);
  // An answer that was asked for before an action must not undo it.
  const turn = useRef(0);

  const run = useCallback(async (request: () => Promise<FirmwareState>) => {
    const mine = ++turn.current;
    try {
      const next = await request();
      if (alive.current && mine === turn.current) {
        setState(next);
        setError(null);
      }
    } catch (err) {
      if (alive.current && mine === turn.current) setError(errorText(err));
    }
  }, []);

  const send = useCallback(async (request: () => Promise<FirmwareState>) => {
    setSending(true);
    await run(request);
    if (alive.current) setSending(false);
  }, [run]);

  const busy = isBusy(state);
  useEffect(() => {
    alive.current = true;
    void run(api.load);
    return () => { alive.current = false; };
  }, [api, run]);
  useEffect(() => {
    if (sending) return undefined;
    const timer = setInterval(() => void run(api.load), busy ? BUSY_MS : IDLE_MS);
    return () => clearInterval(timer);
  }, [api, run, busy, sending]);

  return {
    state,
    error,
    sending,
    reload: () => void send(api.load),
    check: (routers: string[], backup: boolean, prepare = false) => void send(() => api.check(routers, backup, prepare)),
    start: (approvalId: string) => void send(() => api.start(approvalId)),
    stop: () => void send(api.stop),
    dismiss: () => void send(api.dismiss),
  };
}
