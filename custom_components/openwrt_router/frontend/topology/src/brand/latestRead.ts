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
 *
 * A card that also writes has a second way to an old answer: the request went
 * out before the write and comes back after it. `LatestRead.hold` ends the
 * open request while the write is on its way; `ReadOrder` does the same for
 * cards that load on their own timer.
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
  /** Writes on their way; no request starts before they are over. */
  private held = 0;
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
    if (this.open || this.held > 0) {
      this.again = true;
      return;
    }
    this.start();
  }

  /**
   * A write begins: an answer that is still on its way is older than what the
   * write brings, so it is given up, and wishes wait. Call the returned
   * function when the write is over, however it ended; a request that was
   * given up or waited is asked then. Calling it twice does no harm.
   */
  hold(): () => void {
    this.held += 1;
    if (this.open) {
      this.open.abort();
      this.open = null;
      this.again = true;
    }
    let over = false;
    return () => {
      if (over) return;
      over = true;
      this.held -= 1;
      if (this.held === 0 && this.again && !this.closed) this.start();
    };
  }

  /**
   * Asks now: after a change, or when the person taps "Erneut versuchen". An
   * open request is given up, its answer would be older than the wish.
   */
  restart(): void {
    if (this.closed) return;
    if (this.held > 0) {
      this.again = true;
      return;
    }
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
      if (this.held > 0) this.again = true;
      else this.start();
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

/** One request of a `ReadOrder`. */
export interface ReadTurn {
  /** True when this answer may be shown; from then on every older one is out of date. */
  take(): boolean;
  /** True when a newer answer or a write has overtaken this request: its error says nothing any more. */
  overtaken(): boolean;
}

/**
 * For a card with its own timer that also writes: every request draws a turn
 * before it goes out. An answer counts only when nothing newer is shown and
 * no write has ended since it was asked.
 */
export class ReadOrder {
  private asked = 0;
  private floor = 0;

  ask(): ReadTurn {
    const mine = ++this.asked;
    return {
      take: () => {
        if (mine <= this.floor) return false;
        this.floor = mine;
        return true;
      },
      overtaken: () => mine <= this.floor,
    };
  }

  /** A write has ended, also without success: what was asked before may show the state before it. */
  written(): void {
    this.floor = this.asked;
  }
}
