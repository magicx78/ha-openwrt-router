import React from 'react';
import { VIEW_LABEL, type ViewMode } from './viewMode';

interface Props {
  view: ViewMode;
  onChange: (view: ViewMode) => void;
}

const TITLE: Record<ViewMode, string> = {
  simple: 'Einfache Ansicht: das Wichtigste in Alltagssprache',
  expert: 'Expertenansicht: alle Werte und Werkzeuge',
};

/** "Einfach | Experte": in the header of "Einfach" and under "Einst." of "Experte". */
export function ViewSwitch({ view, onChange }: Props) {
  return (
    <div className="view-switch" role="group" aria-label="Ansicht">
      {(['simple', 'expert'] as const).map(v => (
        <button
          key={v}
          type="button"
          className={`view-switch__btn${view === v ? ' active' : ''}`}
          aria-pressed={view === v}
          title={TITLE[v]}
          onClick={() => { if (v !== view) onChange(v); }}
        >
          {VIEW_LABEL[v]}
        </button>
      ))}
    </div>
  );
}
