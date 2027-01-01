/** useLatestRead — loads again with every `refreshKey`, one request at a time, and keeps the newest answer (latestRead.ts). */

import { useCallback, useEffect, useRef, useState } from 'react';
import { EMPTY_READ, LatestRead, ReadOrder, type Read, type ReadState } from './latestRead';

export interface ReadHandle<T> extends ReadState<T> {
  /** Asks now, also after an error; an open request is given up. */
  reload: () => void;
}

/** `read` must stay the same function between renders (it names the list); without one nothing is loaded. */
export function useLatestRead<T>(read: Read<T> | undefined, refreshKey: string = ''): ReadHandle<T> {
  const [state, setState] = useState<ReadState<T>>(EMPTY_READ);
  const reader = useRef<{ read: Read<T>; of: LatestRead<T> } | null>(null);

  const key = useRef(refreshKey);
  key.current = refreshKey;

  // Shown and gone: only then a request is ended. A new `refreshKey` is a wish, it never ends the open request.
  useEffect(() => {
    if (!read) return undefined;
    if (reader.current?.read !== read) reader.current = { read, of: new LatestRead<T>(read, setState) };
    const { of } = reader.current;
    of.show(key.current);
    return () => of.close();
  }, [read]);
  useEffect(() => { reader.current?.of.ask(refreshKey); }, [refreshKey]);

  const reload = useCallback(() => reader.current?.of.restart(), []);
  return { ...state, reload };
}

/**
 * For a card that keeps its own state (it also writes): loads with every
 * `refreshKey`, one request at a time, and hands only the newest answer to
 * `take`. An answer that a later request has overtaken never arrives, and a
 * request without an answer does not pile up more of them. `fail` is told
 * when a request ends with an error.
 *
 * Returns `hold`: call it when a write begins and the function it returns
 * when the write is over. An answer asked before the write never arrives.
 */
export function useFreshLoad<T>(
  load: (() => Promise<T>) | undefined,
  refreshKey: string,
  take: (data: T) => void,
  fail?: (error: unknown) => void,
): () => () => void {
  const to = useRef({ take, fail });
  to.current = { take, fail };
  const reader = useRef<{ load: () => Promise<T>; of: LatestRead<{ value: T }> } | null>(null);
  const key = useRef(refreshKey);
  key.current = refreshKey;

  useEffect(() => {
    if (!load) return undefined;
    if (reader.current?.load !== load) {
      const of = new LatestRead<{ value: T }>(
        () => load().then(value => ({ value })),
        state => {
          if (state.loading) return;
          if (state.error !== null) to.current.fail?.(state.error);
          else if (state.data) to.current.take(state.data.value);
        },
      );
      reader.current = { load, of };
    }
    const { of } = reader.current;
    of.show(key.current);
    return () => of.close();
  }, [load]);
  useEffect(() => { reader.current?.of.ask(refreshKey); }, [refreshKey]);
  return useCallback(() => reader.current?.of.hold() ?? (() => {}), []);
}

/** The order of the requests of one card (latestRead.ts); the same object for its whole life. */
export function useReadOrder(): ReadOrder {
  return useState(() => new ReadOrder())[0];
}
