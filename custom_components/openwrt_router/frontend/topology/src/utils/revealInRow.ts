/**
 * revealInRow — bring the active item of a sideways scrolling row (phone tab
 * bar, Enterprise sub-tabs) fully into view (1.59.11).
 *
 * Only the row itself scrolls, never the page or Home Assistant around it,
 * and only when the row overflows sideways: on the desktop, where the rows
 * fit (or the sidebar is a column), nothing moves. The margin keeps the item
 * clear of the scroll shadow at the edge. Smooth only on a change and never
 * under prefers-reduced-motion.
 */

export const REVEAL_MARGIN_PX = 24;

export interface RowBox { scrollLeft: number; clientWidth: number; scrollWidth: number }

/**
 * New scrollLeft for the row so that the item (its start and width in the
 * row's content coordinates) sits inside the visible part with ``margin``
 * on both sides; null when nothing has to move.
 */
export function revealScrollLeft(row: RowBox, itemStart: number, itemWidth: number, margin = REVEAL_MARGIN_PX): number | null {
  const maxLeft = row.scrollWidth - row.clientWidth;
  if (maxLeft <= 0) return null;
  const itemEnd = itemStart + itemWidth;
  let target: number;
  if (itemStart - margin < row.scrollLeft) target = itemStart - margin;
  else if (itemEnd + margin > row.scrollLeft + row.clientWidth) target = itemEnd + margin - row.clientWidth;
  else return null;
  target = Math.round(Math.min(maxLeft, Math.max(0, target)));
  return Math.abs(target - row.scrollLeft) < 1 ? null : target;
}

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

export function revealInRow(row: HTMLElement | null, item: HTMLElement | null, smooth: boolean): void {
  if (!row || !item) return;
  const rowRect = row.getBoundingClientRect();
  const itemRect = item.getBoundingClientRect();
  const left = revealScrollLeft(row, itemRect.left - rowRect.left + row.scrollLeft, itemRect.width);
  if (left === null) return;
  row.scrollTo({ left, behavior: smooth && !prefersReducedMotion() ? 'smooth' : 'auto' });
}
