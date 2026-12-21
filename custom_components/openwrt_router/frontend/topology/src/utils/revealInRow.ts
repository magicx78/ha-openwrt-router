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
 *
 * 1.59.13 (review of PR #158): a stored glide is the base only while the row
 * is on its way (scrollLeft between start and target) and is dropped on
 * wheel, pointercancel (the browser took a touch over for panning) and
 * scrollend; the clock is performance.now(). Not on pointerdown: the tap on
 * the next tab starts with one and must still be measured against the
 * running glide. A width
 * change below ROW_WIDTH_STEP_PX (a scroll bar appearing) moves nothing.
 */

export const REVEAL_MARGIN_PX = 24;
/** A glide older than this is over (or was taken over by the hand). */
export const GLIDE_MAX_MS = 1000;
/** A width change below this is no rotation or resize (e.g. a scroll bar). */
export const ROW_WIDTH_STEP_PX = 20;

export interface RowBox { scrollLeft: number; clientWidth: number; scrollWidth: number }
export interface Glide { start: number; target: number; at: number }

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

/**
 * Where the row is heading: a fresh glide's target while the row is still on
 * its way there. Once scrollLeft left the stretch between start and target
 * (the hand took over), the row's own position counts again.
 */
export function glideBase(scrollLeft: number, glide: Glide | undefined, now: number): number {
  if (!glide || now - glide.at > GLIDE_MAX_MS) return scrollLeft;
  const lo = Math.min(glide.start, glide.target) - 1;
  const hi = Math.max(glide.start, glide.target) + 1;
  return scrollLeft >= lo && scrollLeft <= hi ? glide.target : scrollLeft;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

// Last smooth target per row; a WeakMap, so a removed row leaves nothing behind.
const glides = new WeakMap<HTMLElement, Glide>();
// Rows that already drop their glide on a hand or the end of the scroll.
const watched = new WeakSet<HTMLElement>();
const GLIDE_ENDS = ['wheel', 'pointercancel', 'scrollend'] as const;

function watchGlideEnd(row: HTMLElement): void {
  if (watched.has(row) || typeof row.addEventListener !== 'function') return;
  watched.add(row);
  const drop = () => { glides.delete(row); };
  for (const type of GLIDE_ENDS) row.addEventListener(type, drop, { passive: true });
}

function clock(): number {
  return typeof performance !== 'undefined' ? performance.now() : 0;
}

export function revealInRow(row: HTMLElement | null, item: HTMLElement | null, smooth: boolean): void {
  if (!row || !item) return;
  const rowRect = row.getBoundingClientRect();
  const itemRect = item.getBoundingClientRect();
  const now = clock();
  const base = glideBase(row.scrollLeft, glides.get(row), now);
  const left = revealScrollLeft(row, itemRect.left - rowRect.left + row.scrollLeft, itemRect.width, REVEAL_MARGIN_PX, base);
  if (left === null) return;
  const glide = smooth && !prefersReducedMotion();
  if (glide) {
    watchGlideEnd(row);
    glides.set(row, { start: row.scrollLeft, target: left, at: now });
  } else glides.delete(row);
  row.scrollTo({ left, behavior: glide ? 'smooth' : 'auto' });
}

type ROConstructor = new (cb: (entries: { contentRect: { width: number } }[]) => void) => {
  observe(el: Element): void; disconnect(): void;
};

/**
 * Calls ``onWidthChange`` when the row's width really changes (rotation,
 * resize, column layout <-> bottom bar) by at least ROW_WIDTH_STEP_PX; not on
 * the observer's first tick, not on a scroll bar appearing (a few pixels,
 * the baseline stays), and never on a scroll (a scroll does not resize). Returns the cleanup that disconnects the observer. Without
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
    if (!live || Math.abs(next - width) < ROW_WIDTH_STEP_PX) return;
    width = next;
    onWidthChange();
  });
  ro.observe(row as unknown as Element);
  return () => { live = false; ro.disconnect(); };
}
