/**
 * FirmwareUpdates — router updates by click, one or all, with or without a
 * backup before. The same parts serve "Einfach" and "Experte"; the expert view
 * adds the order and what the router itself reported.
 */

import React, { useState } from 'react';
import { countLabel } from '../utils/format';
import type { FirmwareApi, FirmwareCheck, FirmwareRouter, FirmwareRun, FirmwareState } from './firmwareApi';
import {
  blockedText, durationText, headTone, headline, isBusy, progress, reasonText, runHeadline, skippedText, stepText, updatable,
} from './firmwareModel';
import { useFirmware } from './useFirmware';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
type Tone = keyof typeof SIGN;

function Sign({ tone }: { tone: Tone }) {
  return <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>;
}

function Detail({ text }: { text: string }) {
  if (!text) return null;
  return (
    <details className="fw-detail">
      <summary>Meldung des Routers</summary>
      <pre>{text}</pre>
    </details>
  );
}

function RouterRow({ router, place, expert, disabled, onUpdate }: {
  router: FirmwareRouter; place: number | null; expert: boolean; disabled: boolean; onUpdate: () => void;
}) {
  const open = router.blocked === null;
  const tone: Tone = open ? 'warn' : router.blocked === 'current' ? 'ok' : 'unknown';
  return (
    <li className={`fw-row simple-tone--${tone}`}>
      <Sign tone={tone} />
      <span className="simple-device__text">
        <span className="simple-device__name">{router.title}</span>
        <span className="simple-device__sub">
          {router.gateway && 'Hauptrouter, '}
          {router.installed ? `OpenWrt ${router.installed}` : 'Version unbekannt'}
          {open ? `, neu ist ${router.target}` : `. ${blockedText(router.blocked as string)}`}
          {expert && place !== null && ` · Reihenfolge ${place}`}
        </span>
      </span>
      {open && (
        <button type="button" className="simple-link fw-btn btn-go" disabled={disabled} onClick={onUpdate} aria-label={`${router.title} aktualisieren`}>
          Aktualisieren
        </button>
      )}
    </li>
  );
}

export function BackupChoice({ on, disabled, onChange }: { on: boolean; disabled: boolean; onChange: (on: boolean) => void }) {
  return (
    <div className="fw-backup">
      <label>
        <input type="checkbox" checked={on} disabled={disabled} onChange={e => onChange(e.target.checked)} />
        <span>
          Vorher ein Backup machen
          <small>Empfohlen. Gesichert werden die Einstellungen des Routers.</small>
        </span>
      </label>
      {!on && (
        <p className="fw-warning" role="status">
          <strong>Ohne Backup:</strong> Geht das Update schief, musst du den Router von Hand neu einrichten.
        </p>
      )}
    </div>
  );
}

/** What the check found, and the one button that really starts. */
export function CheckPanel({ check, sending, onStart, onPrepare, onCancel }: {
  check: FirmwareCheck; sending: boolean; onStart: (approvalId: string) => void; onPrepare: () => void; onCancel: () => void;
}) {
  const good = check.items.filter(i => i.error === null);
  if (check.state === 'running') {
    return (
      <div className="fw-panel" role="status">
        <strong>{countLabel(check.items.length, 'Router wird', 'Router werden')} geprüft …</strong>
        <p>
          {check.prepare
            ? 'Wo „owut“ fehlt, wird es installiert. Sonst wird nichts geändert.'
            : 'Dabei wird noch nichts geändert.'}{' '}
          Das dauert ein bis zwei Minuten.
        </p>
      </div>
    );
  }
  const several = good.length > 1;
  const missing = check.items.some(i => i.error === 'no_owut');
  return (
    <div className="fw-panel" role="group" aria-label="Update bestätigen">
      <strong role="status">
        {good.length === 0 ? 'Das Update ist gerade nicht möglich' : `${countLabel(good.length, 'Router kann', 'Router können')} aktualisiert werden`}
      </strong>
      {check.reason && <p>{reasonText(check.reason)}</p>}
      <ol className="fw-plan">
        {check.items.map(item => (
          <li key={item.entry_id} className={item.error ? 'fw-plan--no' : undefined}>
            <strong>{item.title}</strong>: {item.error ? `geht nicht. ${reasonText(item.error)}` : `${item.installed} auf ${item.target}`}
            {item.lost.length > 0 && (
              <details className="fw-detail">
                <summary>{countLabel(item.lost.length, 'eigene Datei geht', 'eigene Dateien gehen')} verloren</summary>
                <p>Diese Dateien liegen nicht im Ordner der Einstellungen. Sichere sie vorher selbst, wenn du sie brauchst.</p>
                <pre>{item.lost.join('\n')}</pre>
              </details>
            )}
            {item.error && <Detail text={item.detail} />}
          </li>
        ))}
      </ol>
      {missing && (
        <div className="fw-actions">
          <button type="button" className="simple-link fw-btn btn-go" disabled={sending} onClick={onPrepare}>
            „owut“ installieren und neu prüfen
          </button>
          <span className="simple-note">
            Das ist ein kleines Programm von OpenWrt für Updates. Es kommt aus der Paketquelle des Routers.
          </span>
        </div>
      )}
      {good.length > 0 && check.approval_id && (
        <>
          <ul className="fw-facts">
            <li>{durationText(good.length)} Jeder Router startet dabei neu, sein WLAN ist so lange weg.</li>
            {several && <li>Der Hauptrouter kommt zuletzt. Beim ersten Fehler hört das Update auf.</li>}
            <li>Einstellungen und Zusatzpakete bleiben erhalten.</li>
            <li>{check.backup ? 'Vor jedem Router wird ein Backup gemacht.' : <strong>Es wird kein Backup gemacht.</strong>}</li>
            <li>Der Router holt das Update direkt bei OpenWrt und schickt dafür sein Gerätemodell und die Liste seiner Pakete dorthin.</li>
            <li>Nimm keinen Router vom Strom, solange das Update läuft.</li>
          </ul>
          <div className="fw-actions">
            <button type="button" className="simple-link fw-btn btn-go" disabled={sending} onClick={() => onStart(check.approval_id as string)}>
              {several ? `Jetzt ${good.length} Router aktualisieren` : 'Jetzt aktualisieren'}
            </button>
            <button type="button" className="simple-link fw-btn" disabled={sending} onClick={onCancel}>Abbrechen</button>
          </div>
        </>
      )}
      {!(good.length > 0 && check.approval_id) && (
        <div className="fw-actions">
          <button type="button" className="simple-link fw-btn" disabled={sending} onClick={onCancel}>Schließen</button>
        </div>
      )}
    </div>
  );
}

export function RunPanel({ run, sending, onStop, onDismiss }: { run: FirmwareRun; sending: boolean; onStop: () => void; onDismiss: () => void }) {
  const head = runHeadline(run);
  const running = run.state === 'running';
  return (
    <div className="fw-panel">
      {/* a finished run is no state of the routers: no simple-tone--ok, or the line in „Einfach“ shows a tick */}
      <div className={`fw-run-head ${head.tone === 'ok' ? 'fw-run-head--done' : `simple-tone--${head.tone}`}`} role="status"><Sign tone={head.tone} /><strong className="fw-run__title">{head.text}</strong></div>
      {!run.backup && <p>Ohne Backup gestartet.</p>}
      <ol className="fw-steps">
        {run.items.map(item => {
          const bar = progress(item.step, run.backup);
          const tone: Tone = item.step === 'done' ? 'ok' : item.step === 'failed' ? 'bad' : bar ? 'warn' : 'unknown';
          return (
            <li key={item.entry_id} className={`simple-tone--${tone}`}>
              <strong>{item.title}</strong>
              <span className="fw-step">
                {item.step === 'failed' ? reasonText(item.reason) : item.step === 'skipped' ? skippedText(item) : stepText(item.step)}
              </span>
              {bar && <progress value={bar.done} max={bar.total} aria-label={`${item.title}: Schritt ${bar.done} von ${bar.total}`} />}
              {item.step === 'failed' && <Detail text={item.detail} />}
            </li>
          );
        })}
      </ol>
      {running && !run.stopping && (
        <div className="fw-actions">
          <button type="button" className="simple-link fw-btn" disabled={sending} onClick={onStop}>Anhalten</button>
          <span className="simple-note">Ein Router, der schon beschrieben wird, wird noch fertig.</span>
        </div>
      )}
      {!running && (
        <div className="fw-actions">
          <button type="button" className="simple-link fw-btn" disabled={sending} onClick={onDismiss}>Schließen</button>
        </div>
      )}
    </div>
  );
}

export function LockedNote() {
  return (
    <p className="fw-locked" role="note">
      <strong>Noch gesperrt.</strong> Die Updates per Klick sind eingebaut, aber noch nicht freigegeben.
      Bis dahin zeigt diese Seite nur an, was möglich wäre.
    </p>
  );
}

export function TrialNote({ startable }: { startable: boolean }) {
  if (!startable) {
    return (
      <p className="fw-locked" role="note">
        <strong>Hier gerade nicht möglich.</strong> Updates per Klick sind erst für einzelne Router freigegeben.
        Die anderen folgen mit einer späteren Version der Integration. Du musst nichts tun.
      </p>
    );
  }
  return (
    <p className="fw-locked" role="note">
      <strong>Erster Einsatz.</strong> Freigegeben sind nur Router mit dem Knopf „Aktualisieren“, und nur mit
      Backup. Am besten einen nach dem anderen: Erst wenn alles wieder läuft, kommt der nächste.
    </p>
  );
}

export function FirmwareUpdates({ api, expert, initial = null }: { api: FirmwareApi; expert: boolean; initial?: FirmwareState | null }) {
  const fw = useFirmware(api, initial);
  const [backup, setBackup] = useState(true);
  const { state } = fw;
  if (!state) {
    return fw.error
      ? <div className="simple-note" role="status">{fw.error} <button type="button" className="simple-link btn-go" onClick={fw.reload}>Noch einmal versuchen</button></div>
      : <div className="simple-note" role="status">Wird geladen …</div>;
  }
  const open = updatable(state);
  const locked = !state.released;
  const going = isBusy(state) || state.check !== null;
  const tone = headTone(state);
  const disabled = locked || fw.sending || going;
  return (
    <>
      <p className={`fw-head${tone ? ` simple-tone--${tone}` : ''}`}><span className="fw-head__title">{headline(state)}</span></p>
      {locked && <LockedNote />}
      {!locked && state.trial && (open.length > 0 || state.routers.some(r => r.blocked === 'not_released')) && <TrialNote startable={open.length > 0} />}
      {fw.error && <div className="fw-warning" role="alert">{fw.error}</div>}
      {state.run && <RunPanel run={state.run} sending={fw.sending} onStop={fw.stop} onDismiss={fw.dismiss} />}
      {state.check && <CheckPanel check={state.check} sending={fw.sending} onStart={fw.start} onPrepare={() => fw.check((state.check?.items ?? []).map(i => i.entry_id), state.check?.backup ?? true, true)} onCancel={fw.stop} />}
      {!going && open.length > 0 && <BackupChoice on={backup} disabled={disabled || state.trial === true} onChange={setBackup} />}
      {!going && open.length > 1 && (
        <button type="button" className="simple-link fw-btn btn-go fw-all" disabled={disabled} onClick={() => fw.check(open.map(r => r.entry_id), backup)}>
          Alle {open.length} Router aktualisieren
        </button>
      )}
      <ul className="simple-list">
        {state.routers.map(r => (
          <RouterRow
            key={r.entry_id}
            router={r}
            place={r.blocked === null && open.length > 1 ? open.indexOf(r) + 1 : null}
            expert={expert}
            disabled={disabled}
            onUpdate={() => fw.check([r.entry_id], backup)}
          />
        ))}
      </ul>
    </>
  );
}

/** Card in "Einfach"; administrators only. */
export function FirmwareCard({ api, initial = null }: { api: FirmwareApi; initial?: FirmwareState | null }) {
  if (!api.isAdmin()) return null;
  return (
    <section className="simple-card fw">
      <h2>Router-Updates</h2>
      <FirmwareUpdates api={api} expert={false} initial={initial} />
    </section>
  );
}

/** Enterprise tab in "Experte". */
export function FirmwareTab({ api, initial = null }: { api: FirmwareApi; initial?: FirmwareState | null }) {
  return (
    <section className="settings-card fw fw--expert">
      <h3 className="settings-card__heading">Router-Updates (OpenWrt)</h3>
      {api.isAdmin()
        ? <FirmwareUpdates api={api} expert initial={initial} />
        : <div className="settings-info">Router-Updates dürfen nur Administratoren sehen.</div>}
    </section>
  );
}
