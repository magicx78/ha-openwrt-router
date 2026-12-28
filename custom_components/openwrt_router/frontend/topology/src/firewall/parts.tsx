/** parts.tsx — the pieces both firewall views share: switch, change panel, purpose of a network. */

import React, { useEffect, useRef, useState } from 'react';
import type { FirewallRun, Role } from './firewallApi';
import {
  changeLines, CHOOSABLE, leftText, PHASE_TEXT, refusalText, resultText, ROLE_LABEL, RUN_ROUTER_TEXT, SIGN, warningText, type Roles,
} from './firewallModel';
import type { Firewall } from './useFirewall';

/** A switch in the row of its entry. ``on`` null = the routers do not agree. */
export function Toggle({ on, label, disabled, onChange }: { on: boolean | null; label: string; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button" role="switch" aria-checked={on === true} aria-label={label} disabled={disabled}
      className={`wall-switch${on ? ' wall-switch--on' : on === null ? ' wall-switch--mixed' : ''}`} onClick={() => onChange(on !== true)}
    >
      <span aria-hidden="true" />
    </button>
  );
}

function Consent({ fw }: { fw: Firewall }) {
  return (
    <>
      <strong>Darf Home Assistant die Firewall ändern?</strong>
      <p>Bisher wird nur gelesen. Wenn du es erlaubst, bist du so geschützt:</p>
      <ul className="wall-points">
        <li>Du siehst jede Änderung vorher und bestätigst sie.</li>
        <li>Sie läuft erst drei Minuten auf Probe. Ohne deine Bestätigung gelten danach von selbst wieder die alten Regeln.</li>
        <li>Was Home Assistant aussperrt oder dein Netz für das Internet öffnet, wird abgelehnt.</li>
      </ul>
      <div className="wall-buttons">
        <button type="button" className="simple-link wall-go" disabled={fw.busy} onClick={() => fw.allow(true)}>Ja, erlauben und weiter</button>
        <button type="button" className="simple-link" onClick={fw.cancel}>Abbrechen</button>
      </div>
    </>
  );
}

function Ask({ fw, roles }: { fw: Firewall; roles: Roles }) {
  const { request, preview } = fw;
  if (!request) return null;
  if (!fw.data?.enabled) return <Consent fw={fw} />;
  if (!preview) {
    return (
      <>
        <strong>{request.title}</strong>
        {!fw.error && <p role="status">Einen Moment, die Router werden gefragt …</p>}
        <div className="wall-buttons"><button type="button" className="simple-link" onClick={fw.cancel}>Abbrechen</button></div>
      </>
    );
  }
  const same = preview.routers.filter(r => r.error === 'nothing_changes');
  const stopped = preview.routers.filter(r => r.error !== null && r.error !== 'nothing_changes');
  const ready = preview.routers.filter(r => r.error === null);
  const lines = changeLines(ready.flatMap(r => r.changes), roles);
  const warnings = [...new Set(ready.flatMap(r => r.warnings).map(w => warningText(w, roles)))];
  return (
    <>
      <strong>{request.title}</strong>
      {ready.length > 0 && (
        <>
          <p>{ready.length === 1 ? `Geändert wird: ${ready[0].name}.` : `Geändert werden ${ready.length} Router: ${ready.map(r => r.name).join(', ')}.`}</p>
          {lines.length > 0
            ? <ul className="wall-points">{lines.map(l => <li key={l}>{l}</li>)}</ul>
            : <p>Welches Netz grundsätzlich wohin darf, bleibt gleich.</p>}
          {warnings.map(w => <p key={w} className="wall-warning"><span aria-hidden="true">! </span>{w}</p>)}
        </>
      )}
      {stopped.map(r => <p key={r.id} className="wall-warning">{r.name}: {refusalText(r.error!, r.detail)}</p>)}
      {ready.length === 0 && stopped.length === 0 && <p>Es ist schon alles so eingestellt.</p>}
      {ready.length > 0 && same.length > 0 && <p>Schon so eingestellt: {same.map(r => r.name).join(', ')}.</p>}
      {preview.token && <p>Du hast danach drei Minuten zum Ausprobieren. Erst mit „Behalten“ wird gespeichert.</p>}
      <div className="wall-buttons">
        {preview.token && <button type="button" className="simple-link wall-go" disabled={fw.busy} onClick={fw.start}>Ausprobieren</button>}
        {!preview.token && ready.length > 0 && (
          <button type="button" className="simple-link" disabled={fw.busy} onClick={() => fw.ask({ ...request, routers: ready.map(r => r.id) })}>
            Nur auf {ready.map(r => r.name).join(', ')} ändern
          </button>
        )}
        <button type="button" className="simple-link" onClick={fw.cancel}>{preview.token ? 'Abbrechen' : 'Schließen'}</button>
      </div>
    </>
  );
}

function RouterStates({ run }: { run: FirewallRun }) {
  return (
    <ul className="wall-points">
      {run.routers.map(r => (
        <li key={r.entry_id}>{r.title}: {RUN_ROUTER_TEXT[r.state]}{r.reason && `. ${refusalText(r.reason)}`}</li>
      ))}
    </ul>
  );
}

function Running({ fw, run, roles }: { fw: Firewall; run: FirewallRun; roles: Roles }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick(n => n + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  const waiting = run.phase === 'waiting';
  const left = run.until === null ? null : run.until - (Date.now() / 1000 + fw.offset);
  const lines = changeLines(run.changes, roles);
  return (
    <>
      <strong role="status">{PHASE_TEXT[run.phase]}</strong>
      {waiting && lines.length > 0 && <ul className="wall-points">{lines.map(l => <li key={l}>{l}</li>)}</ul>}
      {waiting && (
        <p>
          Probiere kurz aus, was du brauchst: Internet, Drucker, Fernseher. Geht etwas nicht mehr, drücke „Zurück“ oder
          warte einfach ab.
        </p>
      )}
      {waiting && left !== null && <p className="wall-left"><span className="wall-clock">{leftText(left)}</span> Minuten, dann gelten von selbst wieder die alten Regeln.</p>}
      <div className="wall-buttons">
        {waiting && <button type="button" className="simple-link wall-go" disabled={fw.busy} onClick={() => fw.decide(true)}>Alles gut, behalten</button>}
        {(waiting || run.phase === 'applying' || run.phase === 'checking') && (
          <button type="button" className="simple-link" disabled={fw.busy} onClick={() => fw.decide(false)}>Zurück zu den alten Regeln</button>
        )}
      </div>
    </>
  );
}

function Result({ fw, run, roles }: { fw: Firewall; run: FirewallRun; roles: Roles }) {
  const head = resultText(run);
  const lines = run.state === 'done' ? changeLines(run.changes, roles) : [];
  const detail = run.state !== 'done' && run.state !== 'interrupted' && (run.routers.length > 1 || run.routers.some(r => r.reason));
  return (
    <>
      <strong role="status"><span aria-hidden="true">{SIGN[head.tone]} </span>{head.title}</strong>
      {lines.length > 0 && <ul className="wall-points">{lines.map(l => <li key={l}>{l}</li>)}</ul>}
      <p>{head.sub}</p>
      {detail && <RouterStates run={run} />}
      <div className="wall-buttons">
        <button type="button" className="simple-link" disabled={fw.busy} onClick={fw.dismiss}>Verstanden</button>
        {fw.data?.can_undo && <button type="button" className="simple-link" disabled={fw.busy} onClick={fw.undo}>Rückgängig machen</button>}
      </div>
    </>
  );
}

/** Whatever a change needs from the person right now. Comes into view by itself. */
export function ChangePanel({ fw, roles }: { fw: Firewall; roles: Roles }) {
  const box = useRef<HTMLDivElement>(null);
  const run = fw.data?.run ?? null;
  const step = run?.state === 'running' ? `run-${run.phase === 'waiting'}` : fw.request ? (fw.preview ? 'preview' : 'ask') : run ? 'result' : '';
  const first = useRef(true);
  useEffect(() => {
    // a result from an earlier visit does not pull the page
    if (step && !(first.current && step === 'result')) {
      box.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
      box.current?.focus({ preventScroll: true });
    }
    first.current = false;
  }, [step]);
  if (!step) return null;
  const tone = run?.state === 'running' ? 'warn' : fw.request ? 'ask' : run ? resultText(run).tone : 'ask';
  return (
    <div ref={box} tabIndex={-1} className={`wall-panel wall-panel--${tone}`} role="group" aria-label="Änderung an der Firewall">
      {run?.state === 'running'
        ? <Running fw={fw} run={run} roles={roles} />
        : fw.request ? <Ask fw={fw} roles={roles} /> : run && <Result fw={fw} run={run} roles={roles} />}
      {fw.error && <p className="wall-warning" role="alert">{fw.error}</p>}
    </div>
  );
}

/** What a network is for: guessed from its name until somebody says it. */
export function RoleSelect({ zone, role, chosen, disabled, onChange }: {
  zone: string; role: Role; chosen: boolean; disabled: boolean; onChange: (role: Role | null) => void;
}) {
  return (
    <select
      className="weekly-select wall-select" aria-label={`Wofür ist das Netz ${zone}?`} disabled={disabled} value={chosen ? role : ''}
      onChange={e => onChange((e.target.value || null) as Role | null)}
    >
      <option value="">{role === 'unknown' ? 'Bitte auswählen' : `${ROLE_LABEL[role]} (vermutet)`}</option>
      {CHOOSABLE.map(r => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
    </select>
  );
}

/** Changing is on: how to switch it off again. */
export function AllowNote({ fw }: { fw: Firewall }) {
  if (!fw.data) return null;
  return fw.data.enabled ? (
    <div className="simple-note">
      Home Assistant darf die Firewall ändern.{' '}
      <button type="button" className="wall-text" disabled={fw.busy || fw.data.run?.state === 'running'} onClick={() => fw.allow(false)}>Wieder sperren</button>
    </div>
  ) : (
    <div className="simple-note">Bisher wird nur gelesen. Beim ersten Schalter fragt Home Assistant, ob es ändern darf.</div>
  );
}

