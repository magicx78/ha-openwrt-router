/**
 * latestRead — a list that is read again and again shows the newest answer.
 *
 * A card that loads with every new snapshot used to send a second request
 * while the first was still open. Whichever answer came last was shown, also
 * when it was the older one. Here one request is open at a time: a wish for
 * new data that arrives meanwhile is remembered and asked once the open
 * request is over. So no answer can overtake a newer one, and a request
 * without an answer does not pile up more of them. A card that closes ends
 * its open request. Pure logic; the hook is in useLatestRead.ts.
 */

export interface ReadState<T> {
  /** The newest answer; kept when a later request fails. */
  data: T | null;
  /** The error of the last request; null after an answer. */
  error: unknown;
  /** A request is open. */
  loading: boolean;
}

export const EMPTY_READ: ReadState<never> = { data: null, error: null, loading: false };

export type Read<T> = (signal: AbortSignal) => Promise<T>;

export class LatestRead<T> {
  private state: ReadState<T> = EMPTY_READ;
  /** The open request; null when none is on its way. */
  private open: AbortController | null = null;
  private again = false;
  private closed = false;
  private asked: string | undefined;
  private readonly read: Read<T>;
  private readonly tell: (state: ReadState<T>) => void;

  constructor(read: Read<T>, tell: (state: ReadState<T>) => void) {
    this.read = read;
    this.tell = tell;
  }

  /**
   * Asks for new data. `key` names the reason (the time of a snapshot): the
   * same key twice in a row is one wish. While a request is open the wish
   * waits for its end.
   */
  ask(key: string): void {
    if (key === this.asked) return;
    this.asked = key;
    if (this.closed) return;
    if (this.open) {
      this.again = true;
      return;
    }
    this.start();
  }

  /**
   * Asks now: after a change, or when the person taps "Erneut versuchen". An
   * open request is given up, its answer would be older than the wish.
   */
  restart(): void {
    if (this.closed) return;
    this.open?.abort();
    this.start();
  }

  /** The card is gone: the open request ends, an answer that still comes is dropped. */
  close(): void {
    this.closed = true;
    this.again = false;
    this.open?.abort();
    this.open = null;
  }

  /** The card is shown (again): a request that was ended by `close` is asked anew. */
  show(key: string): void {
    const back = this.closed;
    this.closed = false;
    if (back && !this.open) {
      this.asked = key;
      this.start();
    } else {
      this.ask(key);
    }
  }

  private start(): void {
    const mine = new AbortController();
    this.open = mine;
    this.again = false;
    this.set({ ...this.state, loading: true });
    let work: Promise<T>;
    try {
      work = this.read(mine.signal);
    } catch (err) {
      work = Promise.reject(err);
    }
    work.then(
      data => this.end(mine, { data, error: null, loading: false }),
      error => this.end(mine, { data: this.state.data, error, loading: false }),
    );
  }

  private end(mine: AbortController, next: ReadState<T>): void {
    // given up (closed or restarted): whatever it brought is older than what is wanted
    if (this.open !== mine) return;
    this.open = null;
    this.set(next);
    if (this.again) this.start();
  }

  private set(next: ReadState<T>): void {
    this.state = next;
    this.tell(next);
  }
}
