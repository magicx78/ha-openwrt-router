/**
 * ReplaceRouter — a router broke, a new one takes over its tasks. Card in
 * "Einfach", Enterprise tab in "Experte" (the same steps, there always with
 * the table of the sockets).
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { saveBlobInBrowser } from '../enterprise/config/configApi';
import type { PlanItem, PortChoice, ReplaceApi, ReplacePlan, ReplaceRouter as Router, ReplaceRun, ReplaceState } from './replaceApi';
import {
  JOB, PHASES, UNCLEAR_HELP, WARNING, backupText, bytesOf, candidates, day, doubled, errorText, itemText, overview, reasonText, runHead, type Tone,
} from './replaceModel';

const IDLE_MS = 60_000;
const BUSY_MS = 4_000;
const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

function Head({ tone, text }: { tone: Tone; text: string }) {
  return (
    <div className={`rr-head simple-tone--${tone}`} role="status">
      <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>
      <strong className="rr-head__title">{text}</strong>
    </div>
  );
}

function Problem({ text }: { text: string | null }) {
  return text ? <div className="rr-note rr-note--bad" role="alert">{text}</div> : null;
}

/** The routers, each with its own button. */
export function RouterRows({ state, onChoose }: { state: ReplaceState; onChoose: (router: Router) => void }) {
  return (
    <ul className="rr-routers">
      {state.routers.map(r => {
        const backup = backupText(r);
        return (
          <li key={r.entry_id} className={`simple-tone--${backup.tone}`}>
            <span className="simple-sign" aria-hidden="true">{SIGN[backup.tone]}</span>
            <span className="rr-routers__text">
              <strong>{r.title}</strong>
              {r.model && <span>{r.model}</span>}
              <span>{backup.text}{!r.online && ' · antwortet gerade nicht'}</span>
            </span>
            <button type="button" className="simple-link rr-btn btn-go" disabled={r.backup !== 'ready'} aria-label={`${r.title} ersetzen`} onClick={() => onChoose(r)}>Ersetzen</button>
          </li>
        );
      })}
    </ul>
  );
}

/** How does the new router get onto the network? */
export function ConnectStep({ router, others, locked, busy, onFile, onPreview, onCancel }: {
  router: Router; others: Router[]; locked: boolean; busy: boolean;
  onFile: () => void; onPreview: (target: string) => void; onCancel: () => void;
}) {
  const [way, setWay] = useState<'new' | 'known'>('new');
  const [target, setTarget] = useState(others.length === 1 ? others[0].entry_id : '');
  return (
    <div className="rr-panel" role="group" aria-label={`${router.title} ersetzen`}>
      <h3>{router.title} ersetzen</h3>
      <p>Auf dem neuen Router muss OpenWrt laufen. Es darf ein ganz anderes Modell sein.</p>
      <fieldset className="rr-ways">
        <legend>Wo ist der neue Router gerade?</legend>
        <label><input type="radio" name="rr-way" checked={way === 'new'} onChange={() => setWay('new')} /> Er ist neu und noch nirgends eingerichtet</label>
        <label><input type="radio" name="rr-way" checked={way === 'known'} onChange={() => setWay('known')} /> Er steht schon in Home Assistant</label>
      </fieldset>
      {way === 'new' ? (
        <>
          <ol className="rr-steps">
            <li>
              Lade die Startdatei herunter. Sie gibt dem neuen Router die Adresse des alten und enthält kein Passwort.
              <button type="button" className="simple-link rr-btn" disabled={locked || busy} onClick={onFile}>Startdatei herunterladen</button>
            </li>
            <li>Schließe einen Computer mit einem Kabel an eine LAN-Buchse des neuen Routers an. Öffne im Browser <code>http://192.168.1.1</code> und melde dich als „root“ an, ein Passwort hat er noch nicht.</li>
            <li>Der neue Router spricht Englisch: Gehe zu „System“, „Backup / Flash Firmware“, tippe auf „Upload archive...“, wähle die Startdatei und bestätige mit „Continue“. Der Router startet neu.</li>
            <li>Zieh den Stecker des alten Routers. Stecke den neuen an seine Stelle, mit denselben Kabeln, und warte drei Minuten.</li>
          </ol>
          <div className="rr-actions">
            <button type="button" className="simple-link rr-btn btn-go" disabled={busy} onClick={() => onPreview(router.entry_id)}>{busy ? 'Wird geprüft …' : 'Angeschlossen, weiter'}</button>
            <button type="button" className="simple-link rr-btn" onClick={onCancel}>Abbrechen</button>
          </div>
        </>
      ) : (
        <>
          {others.length === 0
            ? <p className="rr-note">In Home Assistant antwortet gerade kein anderer Router. Füge den neuen zuerst hinzu: „Einstellungen“, „Geräte &amp; Dienste“, „Integration hinzufügen“, „OpenWrt Router“.</p>
            : (
              <label className="rr-field">
                Der neue Router
                <select value={target} onChange={e => setTarget(e.target.value)}>
                  <option value="">Router auswählen</option>
                  {others.map(r => <option key={r.entry_id} value={r.entry_id}>{r.title}</option>)}
                </select>
              </label>
            )}
          <p>Seine jetzigen Einstellungen werden ersetzt. Zieh vorher den Stecker des alten Routers.</p>
          <div className="rr-actions">
            <button type="button" className="simple-link rr-btn btn-go" disabled={busy || target === ''} onClick={() => onPreview(target)}>{busy ? 'Wird geprüft …' : 'Weiter'}</button>
            <button type="button" className="simple-link rr-btn" onClick={onCancel}>Abbrechen</button>
          </div>
        </>
      )}
    </div>
  );
}

function Items({ title, items }: { title: string; items: PlanItem[] }) {
  if (items.length === 0) return null;
  return (
    <details className="rr-items" open>
      <summary>{title}</summary>
      <ul>{items.map(i => <li key={i.code}>{itemText(i)}</li>)}</ul>
    </details>
  );
}

export function PreviewStep({ plan, title, expert, locked, busy, onPorts, onStart, onCancel }: {
  plan: ReplacePlan; title: string; expert: boolean; locked: boolean; busy: boolean;
  onPorts: (choice: PortChoice) => void; onStart: () => void; onCancel: () => void;
}) {
  const [ports, setPorts] = useState(plan.ports);
  useEffect(() => setPorts(plan.ports), [plan]);
  const twice = doubled(ports);
  const changed = ports.some((p, i) => p.new !== plan.ports[i]?.new);
  const by = (state: PlanItem['state']) => plan.items.filter(i => i.state === state);
  return (
    <div className="rr-panel" role="group" aria-label="Vorschau">
      <h3>Das übernimmt der neue Router</h3>
      <p>
        {plan.old_model ? `Alt: ${plan.old_model}. ` : ''}Neu: {plan.new_model || 'unbekanntes Modell'}. Grundlage ist die Sicherung vom {day(plan.backup_at)}. Spätere
        Änderungen am alten Router fehlen.
      </p>
      <Items title="Darum kümmerst du dich selbst" items={by('missing')} />
      <Items title="Wird anders als vorher" items={by('changed')} />
      <Items title="Wird übernommen" items={by('taken')} />
      {plan.ports.length > 0 && (plan.ports_matter || expert) && (
        <div className="rr-ports">
          <h4>Buchsen</h4>
          <p>So wandern die Kabel. Passt etwas nicht, wähle eine andere Buchse.</p>
          <table>
            <thead><tr><th scope="col">Alt</th><th scope="col">Aufgabe</th><th scope="col">Neu</th></tr></thead>
            <tbody>
              {ports.map(p => (
                <tr key={p.old}>
                  <th scope="row">{p.old}</th>
                  <td>{JOB[p.job]}</td>
                  <td>
                    <select
                      aria-label={`Neue Buchse für ${p.old}`} value={p.new ?? ''} aria-invalid={p.new !== null && twice.includes(p.new)}
                      onChange={e => setPorts(ports.map(q => (q.old === p.old ? { ...q, new: e.target.value || null } : q)))}
                    >
                      <option value="">keine</option>
                      {plan.new_ports.map(n => <option key={n} value={n}>{n}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {twice.length > 0 && <p className="rr-problem" role="status">Eine Buchse ist doppelt vergeben: {twice.join(', ')}</p>}
          {changed && twice.length === 0 && (
            <button type="button" className="simple-link rr-btn btn-go" disabled={busy} onClick={() => onPorts(Object.fromEntries(ports.map(p => [p.old, p.new])))}>Mit dieser Wahl neu prüfen</button>
          )}
        </div>
      )}
      <ul className="rr-facts">
        <li>Der neue Router startet dabei neu. Das dauert etwa drei Minuten{plan.gateway ? ', so lange gibt es kein Internet' : ''}.</li>
        <li>Klappt es nicht, geht er nach etwa sieben Minuten von selbst zu seinen jetzigen Einstellungen zurück.</li>
        <li>Name, Verlauf und Automationen von „{title}“ bleiben in Home Assistant erhalten.</li>
      </ul>
      <div className="rr-actions">
        <button type="button" className="simple-link rr-btn btn-go" disabled={locked || busy || changed} onClick={onStart}>Jetzt umstellen</button>
        <button type="button" className="simple-link rr-btn" onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

export function RunPanel({ run, offline, sending, onUndo, onClose }: {
  run: ReplaceRun; offline: boolean; sending: boolean; onUndo: () => void; onClose: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const head = runHead(run);
  const running = run.state === 'running';
  const at = PHASES.findIndex(p => p.id === run.phase);
  return (
    <div className="rr-panel">
      <Head tone={head.tone} text={head.text} />
      {offline && running && <p className="rr-note" role="status">Gerade keine Verbindung zu Home Assistant. Das ist normal, während der Router neu startet. Es läuft weiter.</p>}
      {run.reason && <p>{reasonText(run.reason)}</p>}
      {running && at >= 0 && (
        <ol className="rr-steps rr-phases">
          {PHASES.map((p, i) => (
            <li key={p.id} className={i < at ? 'rr-phases--done' : i === at ? 'rr-phases--now' : undefined} aria-current={i === at ? 'step' : undefined}>{p.text}</li>
          ))}
        </ol>
      )}
      {run.warnings.map(w => <p key={w} className="rr-note">{WARNING[w] ?? w}</p>)}
      {run.state === 'unclear' && <ol className="rr-steps">{UNCLEAR_HELP.map(t => <li key={t}>{t}</li>)}</ol>}
      {run.state === 'done' && (
        <>
          <p>Prüfe jetzt in Ruhe: Geht das Internet? Finden deine Geräte ihr WLAN? {run.wifi_expected > 0 && `${run.wifi} von ${run.wifi_expected} WLANs senden.`}</p>
          <p>Bis du auf „Alles gut“ tippst, kannst du es zurücknehmen. Danach wird die Kopie der früheren Einstellungen gelöscht{run.extra_entry ? `, und der doppelte Eintrag „${run.target_title}“ verschwindet` : ''}.</p>
          <p>Den alten Router steckst du nicht wieder an, sonst gibt es dieselbe Adresse zweimal. Bevor du ihn weggibst, setze ihn zurück: Auf ihm stehen deine Passwörter.</p>
        </>
      )}
      {!running && (
        <div className="rr-actions">
          <button type="button" className="simple-link rr-btn btn-go" disabled={sending} onClick={onClose}>{run.state === 'done' ? 'Alles gut' : 'Schließen'}</button>
          {run.can_undo && !asking && <button type="button" className="simple-link rr-btn" disabled={sending} onClick={() => setAsking(true)}>Zurücknehmen</button>}
        </div>
      )}
      {asking && run.can_undo && (
        <div className="rr-note" role="group" aria-label="Zurücknehmen bestätigen">
          <p>Der neue Router startet neu und hat danach wieder die Einstellungen von vorher. Die Aufgaben von „{run.old_title}“ macht dann niemand.</p>
          <div className="rr-actions">
            <button type="button" className="simple-link rr-btn btn-go" disabled={sending} onClick={() => { setAsking(false); onUndo(); }}>Ja, zurücknehmen</button>
            <button type="button" className="simple-link rr-btn" onClick={() => setAsking(false)}>Nein</button>
          </div>
        </div>
      )}
    </div>
  );
}

export function ReplaceRouter({ api, state, offline, onState, expert = false }: {
  api: ReplaceApi; state: ReplaceState; offline: boolean; onState: (state: ReplaceState) => void; expert?: boolean;
}) {
  const [old, setOld] = useState<Router | null>(null);
  const [plan, setPlan] = useState<ReplacePlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  const top = useRef<HTMLDivElement>(null);
  const step = `${old?.entry_id}/${plan !== null}/${state.run?.state}`;
  const before = useRef(step);
  // The next step starts at its top, also when the last one was longer than the phone.
  useEffect(() => {
    if (before.current !== step) top.current?.scrollIntoView({ block: 'nearest' });
    before.current = step;
  }, [step]);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const send = async <T,>(request: () => Promise<T>, then: (answer: T) => void, write = false) => {
    setBusy(true);
    setError(null);
    try {
      const answer = await request();
      if (alive.current) then(answer);
    } catch (err) {
      // a write without an answer (502, 504, connection lost) may have arrived
      if (alive.current) setError(write && isUnconfirmed(err) ? UNCONFIRMED_TEXT : errorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };
  const leave = () => { setOld(null); setPlan(null); setError(null); };
  const locked = !state.released;

  if (state.run) {
    return (
      <>
        <div ref={top} className="rr-top" />
        <Problem text={error} />
        <RunPanel run={state.run} offline={offline} sending={busy} onUndo={() => void send(() => api.undo(), onState, true)} onClose={() => void send(() => api.close(), onState, true)} />
      </>
    );
  }
  const head = overview(state);
  return (
    <>
      <div ref={top} className="rr-top" />
      {old === null && <Head tone={head.tone} text={head.text} />}
      {locked && (
        <p className="rr-note" role="note">
          <strong>Umstellen ist noch gesperrt.</strong> Die Vorschau geht schon: Sie liest nur und ändert nichts.
        </p>
      )}
      <Problem text={error} />
      {old === null && (
        <>
          <p>Geht ein Router kaputt, übernimmt ein neuer seine Aufgaben: Netze, WLANs mit Passwörtern, Adressen und Portfreigaben. Nötig ist eine Sicherung aus der Zeit, als der alte noch lief.</p>
          <RouterRows state={state} onChoose={r => { setError(null); setOld(r); }} />
        </>
      )}
      {old && !plan && (
        <ConnectStep
          router={old} others={candidates(state, old.entry_id)} locked={locked} busy={busy} onCancel={leave}
          onFile={() => void send(() => api.startFile(old.entry_id), f => saveBlobInBrowser(new Blob([bytesOf(f.content)], { type: 'application/gzip' }), f.name))}
          onPreview={target => void send(() => api.preview(old.entry_id, target), setPlan)}
        />
      )}
      {old && plan && (
        <PreviewStep
          plan={plan} title={old.title} expert={expert} locked={locked} busy={busy} onCancel={leave}
          onPorts={ports => void send(() => api.preview(plan.old, plan.target, ports), setPlan)}
          onStart={() => void send(() => api.start(plan.preview_id), next => { leave(); onState(next); }, true)}
        />
      )}
    </>
  );
}

/** Loads the state; often while a router is being replaced. */
export function useReplace(api: ReplaceApi, initial: ReplaceState | null) {
  const [state, setState] = useState<ReplaceState | null>(initial);
  const [offline, setOffline] = useState(false);
  // An answer that was asked for before a change must not undo it.
  const turn = useRef(0);
  const accept = useCallback((next: ReplaceState) => { turn.current += 1; setState(next); setOffline(false); }, []);
  const pace = state?.run?.state === 'running' ? BUSY_MS : IDLE_MS;
  const admin = api.isAdmin();
  useEffect(() => {
    if (!admin) return undefined;
    let alive = true;
    const load = () => {
      const mine = turn.current;
      api.load().then(
        next => { if (alive && mine === turn.current) { setState(next); setOffline(false); } },
        () => { if (alive) setOffline(true); },
      );
    };
    load();
    const timer = setInterval(load, pace);
    return () => { alive = false; clearInterval(timer); };
  }, [api, admin, pace]);
  return { state, offline, accept };
}

/** Card in "Einfach"; administrators only. */
export function ReplaceRouterCard({ api, initial = null }: { api: ReplaceApi; initial?: ReplaceState | null }) {
  const { state, offline, accept } = useReplace(api, initial);
  if (!api.isAdmin() || !state || (state.routers.length === 0 && !state.run)) return null;
  return (
    <section className="simple-card rr">
      <h2>Router ersetzen</h2>
      <ReplaceRouter api={api} state={state} offline={offline} onState={accept} />
    </section>
  );
}

/** Enterprise tab in "Experte". */
export function ReplaceRouterTab({ api, initial = null }: { api: ReplaceApi; initial?: ReplaceState | null }) {
  const { state, offline, accept } = useReplace(api, initial);
  return (
    <section className="settings-card rr rr--expert">
      <h3 className="view-title">Router ersetzen</h3>
      {!api.isAdmin()
        ? <div className="settings-info">Router dürfen nur Administratoren ersetzen.</div>
        : state
          ? <ReplaceRouter api={api} state={state} offline={offline} onState={accept} expert />
          : <div className="settings-info" role="status">{offline ? 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.' : 'Wird geladen …'}</div>}
    </section>
  );
}
