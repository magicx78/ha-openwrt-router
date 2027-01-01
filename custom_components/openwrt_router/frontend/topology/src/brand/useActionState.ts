/** useActionState — runs one action at a time and says in shared words how it is going (actionState.ts). */

import { useCallback, useEffect, useRef, useState } from 'react';
import { failed, finished, writeFailed, IDLE, isBusy, slowed, SLOW_MS, started, type ActionState } from './actionState';

export interface RunOptions<T> {
  /** 'checking' for a preview or a test, 'running' (default) for the action itself. */
  phase?: 'checking' | 'running';
  /** Sentence while it runs. */
  text?: string;
  /** Sentence when it is done; a function gets the result. `null` shows nothing (the card shows the result itself). */
  done?: string | null | ((result: T) => string | null);
  /** The card's own sentence for an error; `undefined` falls back to the shared one. */
  errorText?: (err: unknown) => string | undefined;
  /**
   * The card's own sentence when no confirmation came back (504, connection
   * lost): what to look at before trying again. Only for the action itself
   * (phase 'running'); a check changes nothing and may simply be repeated.
   */
  unclearText?: string;
}

export interface ActionHandle {
  state: ActionState;
  busy: boolean;
  /** Resolves to the result, or to `undefined` when it failed or another action was still running. */
  run: <T>(work: () => Promise<T>, options?: RunOptions<T>) => Promise<T | undefined>;
  /** Show "waits for your yes" (a question is open). */
  ask: (text?: string) => void;
  reset: () => void;
}

export function useActionState(slowMs: number = SLOW_MS): ActionHandle {
  const [state, setState] = useState<ActionState>(IDLE);
  const alive = useRef(true);
  const working = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const run = useCallback(async <T,>(work: () => Promise<T>, options: RunOptions<T> = {}): Promise<T | undefined> => {
    // A second tap while the first still runs does nothing.
    if (working.current) return undefined;
    working.current = true;
    setState(started(options.phase ?? 'running', options.text));
    const timer = setTimeout(() => { if (alive.current) setState(slowed); }, slowMs);
    let result: T;
    try {
      result = await work();
    } catch (err) {
      if (alive.current) {
        const checking = options.phase === 'checking';
        setState(checking ? failed(err, options.errorText?.(err)) : writeFailed(err, options.errorText?.(err), options.unclearText));
      }
      return undefined;
    } finally {
      clearTimeout(timer);
      working.current = false;
    }
    // Outside the try: a sentence that cannot be built must not turn a done action into a failed one.
    if (alive.current) {
      const done = typeof options.done === 'function' ? options.done(result) : options.done;
      setState(done === null ? IDLE : finished(done));
    }
    return result;
  }, [slowMs]);

  const ask = useCallback((text?: string) => { if (!working.current) setState(started('waiting', text)); }, []);
  const reset = useCallback(() => { if (!working.current) setState(IDLE); }, []);
  return { state, busy: isBusy(state), run, ask, reset };
}
