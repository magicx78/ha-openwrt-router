/** Parts both views of the weekly report share. */

import React from 'react';
import type { WeeklyReport } from './weeklyApi';
import { weekOption } from './weeklyModel';

export function WeekSelect({ weeks, report, onChoose }: {
  weeks: WeeklyReport[]; report: WeeklyReport; onChoose: (start: string) => void;
}) {
  return (
    <select className="weekly-select" aria-label="Woche wählen" value={report.start} onChange={e => onChoose(e.target.value)}>
      {weeks.map(w => <option key={w.start} value={w.start}>{weekOption(w)}</option>)}
    </select>
  );
}

/** For administrators only; everybody else does not see it (the backend refuses them anyway). */
export function NotifySwitch({ on, busy, onChange }: { on: boolean; busy: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="weekly-notify">
      <input type="checkbox" checked={on} disabled={busy} onChange={e => onChange(e.target.checked)} />
      <span>
        Montags ab 8 Uhr eine Meldung in Home Assistant zeigen
        <small>Alle Benutzer von Home Assistant sehen sie, mit Zahlen, aber ohne Namen von Geräten.</small>
      </span>
    </label>
  );
}
