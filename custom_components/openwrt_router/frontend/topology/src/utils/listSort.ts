/** Sorting of the lists in "Experte": unknown values last in both directions, equal rows keep their order. */

export interface Sort { key: string; desc: boolean }
type Value = string | number | null | undefined;

// numeric: "lan10" after "lan9", and addresses in their real order
const TEXT = new Intl.Collator('de', { numeric: true, sensitivity: 'base' });

export function sortRows<T>(rows: readonly T[], value: (row: T) => Value, desc: boolean): T[] {
  const unknown = (v: Value) => v == null || v === '' || (typeof v === 'number' && !Number.isFinite(v));
  return [...rows].sort((a, b) => {
    const x = value(a), y = value(b);
    if (unknown(x) || unknown(y)) return Number(unknown(x)) - Number(unknown(y));
    const order = typeof x === 'number' && typeof y === 'number' ? x - y : TEXT.compare(String(x), String(y));
    return desc ? -order : order;
  });
}

/** Worst first. */
export const STATUS_RANK: Record<string, number> = { offline: 0, warning: 1, online: 2 };

/** A tap on a column title: its own first direction, then the other one ("-key" sorts downwards). */
export function nextHeadSort(current: string, first: string): string {
  return current === first ? (first.startsWith('-') ? first.slice(1) : `-${first}`) : first;
}
