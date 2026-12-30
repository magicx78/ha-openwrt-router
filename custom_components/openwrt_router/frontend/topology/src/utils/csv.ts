import { saveBlob } from './saveBlob';

export type CsvCell = string | number | null | undefined;

/**
 * For Excel and the like: UTF-8 with BOM, semicolons, CRLF. A text that a
 * spreadsheet would run as a formula gets an apostrophe in front: device
 * names come from the devices themselves.
 */
export function csvText(rows: ReadonlyArray<ReadonlyArray<CsvCell>>): string {
  const cell = (v: CsvCell): string => {
    if (v == null) return '';
    if (typeof v === 'number') return Number.isFinite(v) ? String(v) : '';
    const text = /^\s*[=+\-@]|^[\t\r\n]/.test(v) ? `'${v}` : v;
    return /[";\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  return `\uFEFF${rows.map(r => r.map(cell).join(';')).join('\r\n')}\r\n`;
}

/** Saves the rows as "openwrt-<name>_<date>_<time>.csv", in the browser only. */
export function saveCsv(name: string, rows: ReadonlyArray<ReadonlyArray<CsvCell>>, now = new Date()): void {
  const stamp = now.toLocaleString('sv-SE').slice(0, 16).replace(' ', '_').replace(':', '-');
  saveBlob(new Blob([csvText(rows)], { type: 'text/csv;charset=utf-8' }), `openwrt-${name}_${stamp}.csv`);
}
