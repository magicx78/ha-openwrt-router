/** ListTools — sorting and "CSV" above a list in "Experte". One line, also on a phone. */

import React from 'react';
import type { Sort } from '../utils/listSort';

export interface SortOption { key: string; label: string; /** First direction is downwards (most first). */ desc?: boolean }

interface Props {
  /** The first one is the list's own order and has no direction. */
  options: SortOption[];
  sort: Sort;
  onSort: (sort: Sort) => void;
  onCsv: () => void;
}

export function ListTools({ options, sort, onSort, onCsv }: Props) {
  const own = sort.key === options[0].key;
  return (
    <div className="list-tools">
      <select className="status-bar__select" aria-label="Sortieren nach" value={sort.key}
        onChange={e => onSort({ key: e.target.value, desc: options.find(o => o.key === e.target.value)?.desc ?? false })}>
        {options.map(o => <option key={o.key} value={o.key}>{o.label}</option>)}
      </select>
      {!own && (
        <button type="button" className="diag-btn" title="Reihenfolge umdrehen"
          aria-label={sort.desc ? 'Absteigend sortiert, umdrehen' : 'Aufsteigend sortiert, umdrehen'}
          onClick={() => onSort({ ...sort, desc: !sort.desc })}>
          {sort.desc ? '↓' : '↑'}
        </button>
      )}
      <CsvButton onClick={onCsv} />
    </div>
  );
}

export function CsvButton({ onClick }: { onClick: () => void }) {
  return <button type="button" className="diag-btn list-tools__csv" title="Als Tabelle speichern (CSV)" aria-label="Als Tabelle speichern (CSV)" onClick={onClick}>CSV</button>;
}
