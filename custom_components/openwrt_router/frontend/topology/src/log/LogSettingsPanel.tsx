/** LogSettingsPanel — what is kept, who may read it, how much there is, and deleting it (administrators only). */

import React, { useCallback, useEffect, useState } from 'react';
import { ActionNote, BigSwitch, ErrorNote } from '../brand/Controls';
import { plainError } from '../brand/plainError';
import { useActionState } from '../brand/useActionState';
import { useReadOrder } from '../brand/useLatestRead';
import type { LogApi } from './logApi';
import { changeFailedText, deletedText, deleteFailedText, sizeText, type LogSettings, type LogSwitch } from './logModel';

/** What a switch is called, on its row and in a hint. */
const SWITCH_TITLE: Record<LogSwitch, string> = {
  enabled: 'Router-Meldungen aufheben',
  presence: 'Auch Kommen und Gehen der Geräte',
  assistant: 'KI darf mitlesen',
};

const ROWS: ReadonlyArray<{ id: LogSwitch; title: string; text: string }> = [
  {
    id: 'enabled', title: SWITCH_TITLE.enabled,
    text: 'Home Assistant bewahrt auf, was deine Router melden: Warnungen 90 Tage, das meiste andere 30 Tage. Ohne Namen, Passwörter und Adressen deiner Geräte.',
  },
  {
    id: 'presence', title: SWITCH_TITLE.presence,
    text: 'Dann steht im Protokoll, wann welches Gerät ins WLAN kam und ging, für 7 Tage. Daraus lässt sich ablesen, wer wann zu Hause war.',
  },
  {
    id: 'assistant', title: SWITCH_TITLE.assistant,
    text: 'Ein Sprachmodell, das du über den KI-Zugang verbunden hast, darf im Protokoll suchen. Es sieht keine Gerätenamen und nie, wer kam und ging.',
  },
];

const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE');

export function LogSettingsPanel({ api, onChanged, initial = null }: { api: LogApi; onChanged: () => void; initial?: LogSettings | null }) {
  const [state, setState] = useState<LogSettings | null>(initial);
  const [error, setError] = useState<unknown>(null);
  const [ask, setAsk] = useState(false);
  const [mac, setMac] = useState('');
  const action = useActionState();
  const busy = action.busy;

  // an answer asked before a change must not undo it
  const order = useReadOrder();

  const load = useCallback(() => {
    const turn = order.ask();
    return api.settings().then(
      s => { if (turn.take()) { setState(s); setError(null); } },
      err => { if (!turn.overtaken()) setError(err); },
    );
  }, [api, order]);
  useEffect(() => { void load(); }, [load]);

  const run = async (work: () => Promise<LogSettings>, done: (s: LogSettings) => string | null, errorText?: (err: unknown) => string | undefined) => {
    const now = await action.run(() => work().finally(() => order.written()), { done, errorText });
    if (!now) {
      // A refused change may still have done a part (off holds, on does not): show what is in force, never what was asked for.
      await load();
      onChanged();
      return;
    }
    setState(now);
    setAsk(false);
    onChanged();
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
                  onChange={on => void run(() => api.change({ [r.id]: on }), () => null, err => changeFailedText(err, on))} />
              </li>
            ))}
          </ul>
          <p className="log-hint">
            {state.bytes === null
              ? 'Wie viel gespeichert ist, lässt sich gerade nicht feststellen.'
              : state.bytes > 0
              ? `Belegt: ${sizeText(state.bytes)} von höchstens 50 MB${state.oldestDay ? `, das Älteste ist vom ${day(state.oldestDay)}` : ''}.`
              : 'Noch nichts gespeichert. Neue Meldungen werden alle zehn Minuten gesichert.'}
          </p>
          {state.notStored.length > 0 && (
            <p className="log-hint log-hint--off" role="alert">
              Ausgeschaltet, aber noch nicht gespeichert: {state.notStored.map(id => SWITCH_TITLE[id]).join(', ')}. Nach einem Neustart von Home Assistant kann das wieder an sein. Home Assistant versucht weiter zu speichern. Prüfe, ob auf dem Speicher von Home Assistant noch Platz ist.
            </p>
          )}
          {state.problems.includes('write_failed') && <p className="log-hint log-hint--off" role="alert">Die letzten Meldungen ließen sich nicht speichern. Prüfe, ob auf dem Speicher von Home Assistant noch Platz ist.</p>}
          {state.problems.includes('not_deleted') && (
            <p className="log-hint log-hint--off" role="alert">
              Nicht alles, was gelöscht werden sollte, ließ sich löschen. Ein Teil liegt noch auf dem Speicher von Home Assistant. Versuche es noch einmal. Die Meldungen eines entfernten Routers versucht Home Assistant von selbst weiter zu löschen.
            </p>
          )}
          {state.problems.includes('router_gone') && (
            <p className="log-hint log-hint--off" role="alert">
              Im Protokoll liegen noch Meldungen von Routern, die nicht mehr eingerichtet sind. Die Liste zeigt sie nicht. Sie verschwinden nach ihrer Frist, spätestens nach 90 Tagen, oder sofort mit „Alles löschen“.
            </p>
          )}
          {state.unmappedUntil && (
            <p className="log-hint log-hint--off" role="alert">
              Die Einstellungen des Protokolls sind verloren gegangen. Einträge bis zum {day(state.unmappedUntil)} lassen sich keinem Gerät mehr zuordnen, „Gerät löschen“ findet sie nicht. Sie verschwinden nach ihrer Frist, spätestens nach 90 Tagen, oder sofort mit „Alles löschen“.
            </p>
          )}
          {state.receiving && <p className="log-hint">Ein Router schickt sein Protokoll zusätzlich über das Netz an Home Assistant (UDP, Port 5514). Damit werden Lücken gefüllt.</p>}
          <div className="log-delete">
            <label>Ein Gerät aus dem Protokoll löschen{' '}
              <input type="text" value={mac} placeholder="MAC-Adresse" autoComplete="off" spellCheck={false} maxLength={17} onChange={e => setMac(e.target.value)} />
            </label>
            <button type="button" className="diag-btn" disabled={busy || !/^([0-9a-f]{2}[:-]){5}[0-9a-f]{2}$/i.test(mac.trim())}
              onClick={() => void run(() => api.forget(mac.trim()), s => deletedText(s.deleted ?? 0, s.complete), deleteFailedText)}>Gerät löschen</button>
          </div>
          {!ask && <button type="button" className="diag-btn btn-danger" disabled={busy} onClick={() => setAsk(true)}>Alles löschen</button>}
          {ask && (
            <div className="change-ask" role="group" aria-label="Wirklich alles löschen?">
              <p>Alle gespeicherten Meldungen der Router und der Integration werden gelöscht. Das lässt sich nicht zurückholen. Änderungen und Internet-Protokoll bleiben.</p>
              <button type="button" className="diag-btn btn-danger" autoFocus disabled={busy} onClick={() => void run(() => api.forget(null), () => 'Alles gelöscht.', deleteFailedText)}>Ja, alles löschen</button>
              <button type="button" className="diag-btn" disabled={busy} onClick={() => setAsk(false)}>Abbrechen</button>
            </div>
          )}
          {(!busy || action.state.slow) && <ActionNote state={action.state} />}
        </>
      )}
    </section>
  );
}
