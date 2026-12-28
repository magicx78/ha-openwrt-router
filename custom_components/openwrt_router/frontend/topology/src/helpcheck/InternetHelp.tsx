/** InternetHelp — view "Einfach": one button, and one sentence that says where the problem is. */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { TopologyFetchError } from '../api';
import {
  helpAnswer, helpHints, stepView, unreachableAnswer, type HelpAnswer, type HelpApi, type HelpResult,
} from './helpModel';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;

export type HelpState =
  | { kind: 'idle' }
  | { kind: 'running' }
  | { kind: 'done'; answer: HelpAnswer; result: HelpResult | null }
  | { kind: 'failed' };

/** One run: the device's own test first, so the backend can weigh it. */
export async function runHelp(api: HelpApi, connected: () => boolean): Promise<HelpState> {
  const online = await api.deviceOnline();
  try {
    const result = await api.check(online);
    return { kind: 'done', answer: helpAnswer(result), result };
  } catch (err) {
    // An HTTP status means that Home Assistant is there, except from a proxy or cloud in front of it.
    const status = err instanceof TopologyFetchError ? err.status : null;
    if (status !== null && ![502, 503, 504].includes(status)) return { kind: 'failed' };
    return { kind: 'done', answer: unreachableAnswer(connected(), online), result: null };
  }
}

export function HelpResultView({ answer, result }: { answer: HelpAnswer; result: HelpResult | null }) {
  const steps = (result?.steps ?? []).map(stepView);
  return (
    <div className="help-result">
      <div className={`help-answer simple-tone--${answer.tone}`}>
        <span className="simple-sign" aria-hidden="true">{SIGN[answer.tone]}</span>
        <strong className="help-answer__title">{answer.title}</strong>
      </div>
      {result && helpHints(result).map(hint => <p key={hint} className="help-hint">{hint}</p>)}
      {answer.todo.length > 0 && (
        <>
          <h3 className="help-sub">Das kannst du tun</h3>
          <ol className="help-todo">{answer.todo.map(line => <li key={line}>{line}</li>)}</ol>
        </>
      )}
      {steps.length > 0 && (
        <>
          <h3 className="help-sub">Das wurde geprüft</h3>
          <ul className="help-steps">
            {steps.map(s => (
              <li key={s.id} className={`simple-tone--${s.tone}`}>
                <span className="help-steps__sign" aria-hidden="true">{SIGN[s.tone]}</span>
                <span><strong>{s.label}:</strong> {s.text}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export function InternetHelp({ api, initial = { kind: 'idle' } }: { api: HelpApi; initial?: HelpState }) {
  const [state, setState] = useState<HelpState>(initial);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const start = useCallback(async () => {
    setState({ kind: 'running' });
    const next = await runHelp(api, () => navigator.onLine !== false);
    if (alive.current) setState(next);
  }, [api]);

  const running = state.kind === 'running';
  return (
    <section className="simple-card help" aria-label="Hilfe bei Internetproblemen">
      <div className="help-row">
        <span className="help-row__text">Klappt etwas nicht?</span>
        <button type="button" className="simple-link help-button btn-go" disabled={running} onClick={() => void start()}>
          {running ? 'Wird geprüft …' : state.kind === 'idle' ? 'Mein Internet geht nicht' : 'Noch einmal prüfen'}
        </button>
      </div>
      <div role="status">
        {running && <p className="help-hint">Dein Gerät, WLAN, Router und Internet werden geprüft. Das dauert ein paar Sekunden, bei einer Störung bis zu einer Minute.</p>}
        {state.kind === 'failed' && <p className="help-hint">Die Prüfung hat nicht geklappt. Versuche es in einer Minute noch einmal.</p>}
        {state.kind === 'done' && <HelpResultView answer={state.answer} result={state.result} />}
      </div>
      {state.kind === 'done' && (
        <button type="button" className="simple-link" onClick={() => setState({ kind: 'idle' })}>Schließen</button>
      )}
    </section>
  );
}
