/**
 * readLimit — a read that gets no answer is given up, so no card waits forever.
 *
 * Without imports, so that also the clients with their own fetch (the
 * Enterprise modules) can use it; each one says in its own error what "too
 * late" is. Only for reads: an action that writes may take long on a router,
 * and giving it up would call a running change "failed".
 */

export const READ_LIMIT_MS = 90_000;

/** What the person reads when a read was given up. */
export const READ_LATE_TEXT = 'Home Assistant braucht zu lange für die Antwort. Versuche es in einer Minute noch einmal.';

/**
 * Give a read at most `ms`. `late` builds the error for "no answer in time".
 * The signal ends a fetch; the race also ends a read that cannot be aborted
 * (hass.callApi). An answer that comes after the limit is dropped. `stop` is
 * the caller's own signal: a card that closes ends its read the same way.
 */
export async function limitRead<T>(
  work: (signal: AbortSignal) => Promise<T>,
  late: () => unknown,
  ms: number = READ_LIMIT_MS,
  stop?: AbortSignal,
): Promise<T> {
  const control = new AbortController();
  const ended = (): void => control.abort();
  if (stop?.aborted) ended();
  else stop?.addEventListener('abort', ended, { once: true });
  let timer: ReturnType<typeof setTimeout> | undefined;
  const tooLate = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      reject(late());
      control.abort();
    }, ms);
  });
  const read = work(control.signal);
  // After the limit the read usually rejects once more (AbortError): nobody waits for that.
  read.catch(() => undefined);
  try {
    return await Promise.race([read, tooLate]);
  } finally {
    clearTimeout(timer);
    stop?.removeEventListener('abort', ended);
  }
}
