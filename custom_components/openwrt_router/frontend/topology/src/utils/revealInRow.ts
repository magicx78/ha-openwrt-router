/**
 * revealInRow — bring the active item of a sideways scrolling row (phone
 * tab bar, Enterprise sub-tabs) fully into view (1.59.11).
 *
 * Only the row itself scrolls, never the page or Home Assistant around it,
 * and only when the row overflows sideways: where the rows fit (or the
 * sidebar is a column), nothing moves. The margin keeps the item clear of the
 * scroll shadow at the edge. Smooth only on a change and never under
 * prefers-reduced-motion. observeRowWidth brings the item back after a
 * rotation or resize.
 */

export const REVEAL_MARGIN_PX = 24;
/** A glide older than this is over (or was taken over by the hand). */
export const GLIDE_MAX_MS = 1000;

export interface RowBox { scrollLeft: number; clientWidth: number; scrollWidth: number }
export interface Glide { target: number; at: number }

/**
 * New scrollLeft for the row so that the item (its start and width in the
 * row's content coordinates) sits inside the visible part with ``margin``
 * on both sides; null when nothing has to move.
 *
 * ``base`` is where the row is heading: the target of a running smooth
 * scroll, else its scrollLeft. A tap during a glide is measured against the
 * glide's end, so the old glide cannot carry the new item under the edge.
 * An item wider than the visible part minus both margins is aligned at its
 * start.
 */
export function revealScrollLeft(
  row: RowBox, itemStart: number, itemWidth: number,
  margin = REVEAL_MARGIN_PX, base = row.scrollLeft,
): number | null {
  const maxLeft = row.scrollWidth - row.clientWidth;
  if (maxLeft <= 0) return null;
  const itemEnd = itemStart + itemWidth;
  let target: number;
  if (itemWidth > row.clientWidth - 2 * margin) target = itemStart - margin;
  else if (itemStart - margin < base) target = itemStart - margin;
  else if (itemEnd + margin > base + row.clientWidth) target = itemEnd + margin - row.clientWidth;
  else return null;
  target = Math.round(Math.min(maxLeft, Math.max(0, target)));
  return Math.abs(target - base) < 1 ? null : target;
}

/** Where the row is heading: a fresh glide's target until it is reached. */
export function glideBase(scrollLeft: number, glide: Glide | undefined, now: number): number {
  if (!glide || now - glide.at > GLIDE_MAX_MS) return scrollLeft;
  return glide.target;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

// Last smooth target per row; a WeakMap, so a removed row leaves nothing behind.
const glides = new WeakMap<HTMLElement, Glide>();

export function revealInRow(row: HTMLElement | null, item: HTMLElement | null, smooth: boolean): void {
  if (!row || !item) return;
  const rowRect = row.getBoundingClientRect();
  const itemRect = item.getBoundingClientRect();
  const now = Date.now();
  const base = glideBase(row.scrollLeft, glides.get(row), now);
  const left = revealScrollLeft(row, itemRect.left - rowRect.left + row.scrollLeft, itemRect.width, REVEAL_MARGIN_PX, base);
  if (left === null) return;
  const glide = smooth && !prefersReducedMotion();
  if (glide) glides.set(row, { target: left, at: now });
  else glides.delete(row);
  row.scrollTo({ left, behavior: glide ? 'smooth' : 'auto' });
}

type ROConstructor = new (cb: (entries: { contentRect: { width: number } }[]) => void) => {
  observe(el: Element): void; disconnect(): void;
};

/**
 * Calls ``onWidthChange`` when the row's width really changes (rotation,
 * resize, column layout <-> bottom bar); not on the observer's first tick,
 * not on a tick with the same width, and never on a scroll (a scroll does not
 * resize). Returns the cleanup that disconnects the observer. Without
 * ResizeObserver it quietly does nothing.
 */
export function observeRowWidth(
  row: { clientWidth: number } | null,
  onWidthChange: () => void,
  RO: ROConstructor | undefined = (globalThis as { ResizeObserver?: ROConstructor }).ResizeObserver,
): () => void {
  if (!row || !RO) return () => {};
  let width = Math.round(row.clientWidth);
  let live = true;
  const ro = new RO(entries => {
    const next = Math.round(entries[entries.length - 1]?.contentRect.width ?? width);
    if (!live || next === width) return;
    width = next;
    onWidthChange();
  });
  ro.observe(row as unknown as Element);
  return () => { live = false; ro.disconnect(); };
}
