/** useLatestRead — loads again with every `refreshKey`, one request at a time, and keeps the newest answer (latestRead.ts). */

import { useCallback, useEffect, useRef, useState } from 'react';
import { EMPTY_READ, LatestRead, type Read, type ReadState } from './latestRead';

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
