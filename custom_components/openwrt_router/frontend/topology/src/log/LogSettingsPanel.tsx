/** LogSettingsPanel — what is kept, who may read it, how much there is, and deleting it (administrators only). */

import React, { useCallback, useEffect, useState } from 'react';
import { BigSwitch, ErrorNote } from '../brand/Controls';
import { plainError } from '../brand/plainError';
import type { LogApi } from './logApi';
import { deletedText, sizeText, type LogSettings, type LogSwitch } from './logModel';

const ROWS: ReadonlyArray<{ id: LogSwitch; title: string; text: string }> = [
  {
    id: 'enabled', title: 'Router-Meldungen aufheben',
    text: 'Home Assistant bewahrt auf, was deine Router melden: Warnungen 90 Tage, das meiste andere 30 Tage. Ohne Namen, Passwörter und Adressen deiner Geräte.',
  },
  {
    id: 'presence', title: 'Auch Kommen und Gehen der Geräte',
    text: 'Dann steht im Protokoll, wann welches Gerät ins WLAN kam und ging, für 7 Tage. Daraus lässt sich ablesen, wer wann zu Hause war.',
  },
  {
    id: 'assistant', title: 'KI darf mitlesen',
    text: 'Ein Sprachmodell, das du über den KI-Zugang verbunden hast, darf im Protokoll suchen. Es sieht keine Gerätenamen und nie, wer kam und ging.',
  },
];

const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE');

export function LogSettingsPanel({ api, onChanged, initial = null }: { api: LogApi; onChanged: () => void; initial?: LogSettings | null }) {
  const [state, setState] = useState<LogSettings | null>(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [ask, setAsk] = useState(false);
  const [mac, setMac] = useState('');
  const [done, setDone] = useState('');

  const load = useCallback(() => api.settings().then(s => { setState(s); setError(null); }, setError), [api]);
  useEffect(() => { void load(); }, [load]);

  const run = (work: Promise<LogSettings>, say: (s: LogSettings) => string) => {
    setBusy(true);
    setDone('');
    work.then(
      s => { setState(s); setError(null); setDone(say(s)); setAsk(false); onChanged(); },
      setError,
    ).finally(() => setBusy(false));
  };

  return (
    <section className="log-settings">
      <h3 className="settings-card__heading">Aufzeichnung</h3>
      {error !== null && <ErrorNote error={plainError(error)} onRetry={state ? undefined : () => void load()} />}
      {state && (
        <>
          <ul className="log-switches">
            {ROWS.map(r => (
              <li key={r.id}>
                <div><strong>{r.title}</strong><p>{r.text}</p></div>
                <BigSwitch on={state[r.id]} label={r.title} disabled={busy || (r.id === 'presence' && !state.enabled && !state.presence)}
                  onChange={on => run(api.change({ [r.id]: on }), () => '')} />
              </li>
            ))}
          </ul>
          <p className="log-hint">
            {state.bytes > 0
              ? `Belegt: ${sizeText(state.bytes)} von höchstens 50 MB${state.oldestDay ? `, das Älteste ist vom ${day(state.oldestDay)}` : ''}.`
              : 'Noch nichts gespeichert. Neue Meldungen werden alle zehn Minuten gesichert.'}
          </p>
          {state.problem && <p className="log-hint log-hint--off" role="alert">Die letzten Meldungen ließen sich nicht speichern. Prüfe, ob auf dem Speicher von Home Assistant noch Platz ist.</p>}
          {state.receiving && <p className="log-hint">Ein Router schickt sein Protokoll zusätzlich über das Netz an Home Assistant (UDP, Port 5514). Damit werden Lücken gefüllt.</p>}
          <div className="log-delete">
            <label>Ein Gerät aus dem Protokoll löschen{' '}
              <input type="text" value={mac} placeholder="MAC-Adresse" autoComplete="off" spellCheck={false} maxLength={17} onChange={e => setMac(e.target.value)} />
            </label>
            <button type="button" className="diag-btn" disabled={busy || !/^([0-9a-f]{2}[:-]){5}[0-9a-f]{2}$/i.test(mac.trim())}
              onClick={() => run(api.forget(mac.trim()), s => deletedText(s.deleted ?? 0))}>Gerät löschen</button>
          </div>
          {!ask && <button type="button" className="diag-btn btn-danger" disabled={busy || state.bytes === 0} onClick={() => setAsk(true)}>Alles löschen</button>}
          {ask && (
            <div className="change-ask" role="group" aria-label="Wirklich alles löschen?">
              <p>Alle gespeicherten Meldungen der Router und der Integration werden gelöscht. Das lässt sich nicht zurückholen. Änderungen und Internet-Protokoll bleiben.</p>
              <button type="button" className="diag-btn btn-danger" autoFocus disabled={busy} onClick={() => run(api.forget(null), () => 'Alles gelöscht.')}>Ja, alles löschen</button>
              <button type="button" className="diag-btn" disabled={busy} onClick={() => setAsk(false)}>Abbrechen</button>
            </div>
          )}
          <p className="log-hint" role="status">{done}</p>
        </>
      )}
    </section>
  );
}
