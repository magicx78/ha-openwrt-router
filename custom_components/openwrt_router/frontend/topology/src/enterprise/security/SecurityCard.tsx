/** SecurityCard — view "Einfach": is everything fine, and if not, what should I do? */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../../brand/useLatestRead';
import type { Overview, SecurityApi, SettingsUpdate } from './securityTypes';
import { errorInfo } from './securityLogic.ts';
import {
  checkedText, quietText, securityHead, securityState, simpleHints, type SimpleHint,
} from './securitySimple.ts';

export interface SecurityCardApi {
  api: () => SecurityApi;
  isAdmin: () => boolean;
}

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
const FIRST = 5;
/** The answer comes from Home Assistant's memory, no router is asked. */
const REFRESH_MS = 5 * 60_000;

function Item({ hint, admin, busy, onChecked }: {
  hint: SimpleHint; admin: boolean; busy: boolean; onChecked: (id: string) => void;
}) {
  return (
    <li className={`simple-problem simple-tone--${hint.tone}`}>
      <span className="simple-sign" aria-hidden="true">{SIGN[hint.tone]}</span>
      <div>
        <div className="simple-problem__title">{hint.title}</div>
        {hint.where && <div className="simple-problem__names">{hint.where}</div>}
        <div className="simple-problem__advice">{hint.advice}</div>
        {admin && (
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => onChecked(hint.id)}
            aria-label={`Das ist in Ordnung: ${hint.title}`}>
            Das ist in Ordnung
          </button>
        )}
      </div>
    </li>
  );
}

export function SecurityCard({ client, initial = null }: { client: SecurityCardApi; initial?: Overview | null }) {
  const [data, setData] = useState<Overview | null>(initial);
  const [error, setError] = useState<{ kind: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [all, setAll] = useState(false);
  const alive = useRef(true);
  // an answer asked before a change must not undo it
  const order = useReadOrder();
  const admin = client.isAdmin();

  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await client.api().overview();
      if (alive.current && turn.take()) { setData(next); setError(null); }
    } catch (err) {
      if (alive.current && !turn.overtaken()) setError(errorInfo(err));
    }
  }, [client, order]);

  useEffect(() => {
    alive.current = true;
    void load();
    const timer = setInterval(() => { if (!document.hidden) void load(); }, REFRESH_MS);
    return () => { alive.current = false; clearInterval(timer); };
  }, [load]);

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await action().finally(() => order.written());
      await load();
    } catch (err) {
      if (alive.current) setError(errorInfo(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const save = (update: SettingsUpdate) => void act(() => client.api().updateSettings(update));

  // Not for this user, or an older backend: the card is simply not there.
  if (data === null && error !== null && (error.kind === 'forbidden' || error.kind === 'not_found')) return null;

  const head = data && securityHead(data);
  const state = data && securityState(data);
  const todo = data && state === 'todo' ? simpleHints(data).todo : [];
  // critical ones are never hidden behind "Alle anzeigen"
  const shown = all ? todo : todo.filter((h, i) => i < FIRST || h.tone === 'bad');
  const noLog = data?.logPath.setting === 'off';
  return (
    <section className="simple-card security">
      <h2>Sicherheit</h2>
      {error && <div className="simple-note" role="status">{error.message}{data && ' Angezeigt wird der letzte Stand.'}</div>}
      {!data && !error && <div className="simple-note" role="status">Wird geladen …</div>}
      {data && head && (
        <>
          <div className={`simple-problem simple-tone--${head.tone}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
            <div>
              <div className="simple-problem__title">{head.title}</div>
              <div className="simple-problem__advice">{head.text}</div>
            </div>
          </div>
          {state === 'off' && (admin ? (
            <>
              <p className="simple-note">
                Home Assistant wertet dann aus, was die Router ohnehin melden. Es sperrt nichts und ändert nichts an den Routern.
              </p>
              <button type="button" className="simple-link btn-go" disabled={busy}
                onClick={() => save({ enabled: true, ...(noLog ? { log_path: 'collector' as const } : {}) })}>
                {busy ? 'Wird eingeschaltet …' : 'Überwachung einschalten'}
              </button>
            </>
          ) : <p className="simple-note">Ein Administrator kann sie einschalten.</p>)}
          {shown.length > 0 && (
            <ul className="simple-list">
              {shown.map(h => (
                <Item key={h.id} hint={h} admin={admin} busy={busy}
                  onChecked={id => void act(() => client.api().setIncidentStatus(id, 'confirmed'))} />
              ))}
            </ul>
          )}
          {(all || shown.length < todo.length) && (
            <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
              {all ? 'Weniger anzeigen' : `Alle ${todo.length} Hinweise anzeigen`}
            </button>
          )}
          {state !== 'off' && (
            <>
              {quietText(data).map(t => <div key={t} className="simple-note">{t}</div>)}
              <details className="simple-help">
                <summary>Was wird geprüft?</summary>
                {checkedText(data).map(t => <p key={t}>{t}</p>)}
                <p>Home Assistant beobachtet nur. Es sperrt nichts und ändert nichts an den Routern.</p>
                {admin && noLog && (
                  <button type="button" className="simple-link" disabled={busy} onClick={() => save({ log_path: 'collector' })}>
                    Auch das Protokoll der Router auswerten
                  </button>
                )}
              </details>
            </>
          )}
        </>
      )}
    </section>
  );
}
