/**
 * ConfigManagerView — Enterprise sub-tab "Konfiguration" (Configuration
 * Manager, plan 8). Router overview → router detail (versions, timeline,
 * drift, comparison, access, approvals) with export and restore assistant.
 *
 * Data is loaded when the tab opens, after every action and on
 * "Aktualisieren". The only repeated request is the bounded re-read while a
 * backup runs (every 5 s, at most 5 min). Nothing is stored in the browser.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../../brand/useLatestRead';
import { useSecondTap } from '../../brand/useSecondTap';
import configCSS from './config.css?inline';
import { clearEnterpriseEntry, peekEnterpriseEntry, type EnterpriseEntry } from '../registry';
import type { Approval, ConfigApi, DriftState, Overview, RouterDetail, RouterSummary, Version } from './configTypes';
import {
  APPROVAL_ACTION_LABEL,
  APPROVAL_STATUS_LABEL,
  capReasonText,
  OPTION_HINT,
  ROUTER_STATE_LABEL,
  SCHEDULE_LABEL,
  archivePath,
  backupRightsMissing,
  backupViewState,
  canAcceptInRow,
  driftRisk,
  driftText,
  errorInfo,
  failureText,
  isAccessFailure,
  isTransportFailure,
  formatRelative,
  formatTime,
  isDriftOpen,
  isForeignExport,
  isOwnDrift,
  label,
  lastBackupText,
  latestVersion,
  partialInfo,
  routerRisk,
  routerViewState,
  sanitizeNote,
} from './configLogic.ts';
import { backupLockedUntil, lockBackup } from './backupLock.ts';
import { orderBackup, type BackupOutcome } from './backupOrder.ts';
import { ConfigVersionList } from './ConfigVersionList';
import { ConfigDiffView, type DiffRequest } from './ConfigDiffView';
import { ConfigDriftPanel } from './ConfigDriftPanel';
import { ConfigRestoreCheck } from './ConfigRestoreCheck';
import { ConfigApprovalDialog } from './ConfigApprovalDialog';
import { ConfigAccessPanel } from './ConfigAccessPanel';
import { ConfigEncryption } from './ConfigEncryption';
import { ConfigRouterCompare } from './ConfigRouterCompare';
import { ConfigDeleteDialog, ConfigNoteDialog } from './ConfigVersionDialogs';
import { Badge, ErrorBox, Notice, RiskBadge, Skeleton, Spinner, StaleNote, useBoundedPoll } from './configUi';
import { TermLabel } from '../../glossary/Glossary';

const STATE_TONE: Record<string, string> = {
  ok: 'ok', drift: 'critical', failed: 'critical', blocked: 'warn', partial: 'warn',
  never: 'muted', disabled: 'muted', running: 'info',
};
/** The changes colour the state as they colour the risk. */
const DRIFT_TONE: Record<string, string> = { critical: 'critical', high: 'warn', medium: 'warn', low: 'info' };

// ── Global states (403 / 410 / 503 / conflict) ───────────────────────────

function GlobalError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const info = errorInfo(error);
  if (info.kind === 'forbidden') {
    return <Notice tone="warn"><strong>Nur für Administratoren.</strong> Der Configuration Manager ist auf Administratoren beschränkt.</Notice>;
  }
  if (info.kind === 'gone' || info.kind === 'unavailable' || info.kind === 'network') {
    return (
      <Notice tone="warn">
        {info.kind === 'gone' ? 'Die Integration ist nicht geladen.' : info.message}
        <button type="button" className="diag-btn diag-btn--primary cfg-btn" onClick={onRetry}>Erneut versuchen</button>
      </Notice>
    );
  }
  return <ErrorBox error={error} onRetry={onRetry} />;
}

// ── Overview ─────────────────────────────────────────────────────────────

const OWN_TITLE = 'Von dir oder einer Automatik über Home Assistant geändert, zum Beispiel WLAN an oder aus, Kanalbreite oder Router-Update.';

/** What changed on the router, and "take it over" right in the row. */
function ChangesCell({ api, r, readOnly, onOpen, onChanged }: {
  api: ConfigApi; r: RouterSummary; readOnly: boolean; onOpen: () => void; onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const d = r.drift;
  if (!d) return <>–</>;
  const open = isDriftOpen(d);
  const accept = async () => {
    if (!d.driftId) return;
    setBusy(true);
    setError(null);
    try {
      await api.driftAck(r.routerId, d.driftId, 'known');
      await onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const risk = driftRisk(d);
  const tone = !open ? '' : risk === 'critical' ? 'cfg-text-critical' : risk === 'low' ? '' : 'cfg-text-warn';
  return (
    <>
      <span className={tone}>{driftText(d)}</span>
      {open && isOwnDrift(d) && <span className="cfg-rrow__own" title={OWN_TITLE}><Badge tone="info">Von dir geändert</Badge></span>}
      {/* The name's button covers the row (row-open); what is here stays on top. */}
      {open && (
        <span className="cfg-rrow__actions">
          {busy ? <Spinner text="Wird übernommen …" /> : (
            <>
              {canAcceptInRow(r) && !readOnly && (
                <button type="button" className="diag-btn diag-btn--primary cfg-btn" onClick={() => void accept()}
                  title="Alles so gewollt: die jetzigen Einstellungen gelten als neuer Stand. Auf dem Router ändert sich nichts.">
                  Übernehmen
                </button>
              )}
              <button type="button" className="diag-btn cfg-btn" onClick={onOpen}>Ansehen</button>
            </>
          )}
          <ErrorBox error={error} />
        </span>
      )}
    </>
  );
}

function RouterList({ api, routers, now, readOnly, onOpen, onChanged }: {
  api: ConfigApi; routers: RouterSummary[]; now: number; readOnly: boolean;
  onOpen: (id: string) => void; onChanged: () => Promise<void>;
}) {
  return (
    <div className="cfg-routers" role="table" aria-label="Router">
      <div className="cfg-rrow cfg-rrow--head" role="row">
        <span role="columnheader">Router</span>
        <span role="columnheader">Backup-Status</span>
        <span role="columnheader">Letztes Backup</span>
        <span role="columnheader">Versionen</span>
        <span role="columnheader">Änderungen am Router</span>
        <span role="columnheader">OpenWrt</span>
        <span role="columnheader">Risiko</span>
      </div>
      {routers.map(r => {
        const st = backupViewState(r);
        const risk = routerRisk(r, now);
        return (
          <div key={r.routerId} role="row" className={`cfg-rrow cfg-rrow--open cfg-rrow--${st} row-open`}>
            <span role="cell">
              <button type="button" className="cfg-rrow__name row-open__btn" onClick={() => onOpen(r.routerId)}>{r.name}</button>
            </span>
            <span role="cell">
              {st === 'running' ? <Spinner text="Backup läuft" /> : <Badge tone={STATE_TONE[st]}>{ROUTER_STATE_LABEL[st]}</Badge>}
              {st === 'blocked' && r.capability.reason && (
                <span className="diag-table__meta">{capReasonText(r.capability.reason)}</span>
              )}
            </span>
            <span role="cell">
              <span className="cfg-cell-label">Letztes Backup: </span>
              {r.lastSuccessAt ? formatRelative(r.lastSuccessAt, now) : '–'}
            </span>
            <span role="cell"><span className="cfg-cell-label">Versionen: </span>{r.versions}</span>
            <span role="cell">
              <span className="cfg-cell-label">Änderungen: </span>
              <ChangesCell api={api} r={r} readOnly={readOnly} onOpen={() => onOpen(r.routerId)} onChanged={onChanged} />
            </span>
            <span role="cell"><span className="cfg-cell-label">OpenWrt: </span>{r.openwrtVersion ?? '–'}</span>
            <span role="cell"><RiskBadge risk={risk === 'none' ? null : risk} /></span>
          </div>
        );
      })}
    </div>
  );
}

// ── Detail ───────────────────────────────────────────────────────────────

type Modal =
  | { kind: 'export'; version: Version; resume?: Approval }
  | { kind: 'restore' | 'note' | 'delete'; version: Version }
  | null;

function RouterDetailView({ api, summary, marked, fleetBusy, now, readOnly, onBack, reloadOverview }: {
  api: ConfigApi;
  summary: RouterSummary;
  /** The version another tab sent the user to. */
  marked: string | null;
  /** Some router of the fleet is backing up (the core runs one at a time). */
  fleetBusy: boolean;
  now: number;
  readOnly: boolean;
  onBack: () => void;
  reloadOverview: () => Promise<void>;
}) {
  const rid = summary.routerId;
  const [detail, setDetail] = useState<RouterDetail | null>(null);
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [drift, setDrift] = useState<DriftState | null>(null);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [errors, setErrors] = useState<Record<string, unknown>>({});
  const [note, setNote] = useState('');
  const [backupBusy, setBackupBusy] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [outcome, setOutcome] = useState<BackupOutcome | null>(null);
  const [versionsAt, setVersionsAt] = useState<number | null>(null);
  const versionsTitle = useRef<HTMLHeadingElement>(null);
  const [modal, setModal] = useState<Modal>(null);
  const [diffReq, setDiffReq] = useState<DiffRequest | null>(null);

  // an answer asked before a change must not undo it
  const order = useReadOrder();
  const load = useCallback(async () => {
    const turn = order.ask();
    const [d, v, dr, ap] = await Promise.allSettled([
      api.router(rid), api.versions(rid, { limit: 50 }), api.drift(rid), api.approvals(rid),
    ]);
    if (!turn.take()) return;
    const err: Record<string, unknown> = {};
    if (d.status === 'fulfilled') setDetail(d.value); else err.detail = d.reason;
    if (v.status === 'fulfilled') { setVersions(v.value); setVersionsAt(Date.now()); } else err.versions = v.reason;
    if (dr.status === 'fulfilled') setDrift(dr.value); else err.drift = dr.reason;
    if (ap.status === 'fulfilled') setApprovals(ap.value); else err.approvals = ap.reason;
    setErrors(err);
  }, [api, rid, order]);
  const noted = (nv: Version) => {
    order.written();
    setVersions(prev => (prev ?? []).map(x => (x.backupId === nv.backupId ? nv : x)));
  };

  useEffect(() => { void load(); }, [load]);

  // A running backup (or our own one waiting in the queue): bounded re-read.
  const running = summary.running || waiting;
  useBoundedPoll(running, () => { void reloadOverview(); });
  const prevRunning = useRef(summary.running);
  useEffect(() => {
    if (prevRunning.current && !summary.running) void load();
    prevRunning.current = summary.running;
  }, [summary.running, load]);
  // Our request waited for another router's backup: done once the fleet is idle.
  useEffect(() => {
    if (waiting && !fleetBusy) setWaiting(false);
  }, [waiting, fleetBusy, now]);

  const [cooldownUntil, setCooldownUntil] = useState<number | null>(() => backupLockedUntil(api, rid, Date.now()));
  useEffect(() => {
    if (cooldownUntil === null) return undefined;
    const t = window.setTimeout(() => setCooldownUntil(null), Math.max(0, cooldownUntil - Date.now()));
    return () => window.clearTimeout(t);
  }, [cooldownUntil]);
  const coolingDown = cooldownUntil !== null;
  const enabled = summary.enabled && (detail?.enabled ?? true);
  // One rule for every button that starts a backup, and for the order itself.
  const backupLocked = backupBusy || running || coolingDown || readOnly || !enabled;
  const sending = useRef(false);

  const backupNow = async () => {
    if (backupLocked || sending.current || backupLockedUntil(api, rid, Date.now()) !== null) return;
    sending.current = true;
    setBackupBusy(true);
    setOutcome(null);
    try {
      const ended = await orderBackup(api, rid, sanitizeNote(note) || undefined).finally(() => order.written());
      setOutcome(ended);
      if (ended.kind === 'refused') {
        const info = errorInfo(ended.error);
        if (info.kind === 'busy') setWaiting(true);
        // Too soon: lock all buttons until Retry-After has passed (no automatic retry).
        if (info.kind === 'rate_limited' && info.retryAfter !== null) setCooldownUntil(lockBackup(api, rid, info.retryAfter, Date.now()));
      }
      if (ended.kind === 'ok' || ended.kind === 'partial') setNote('');
      // also without a confirmation: the list shows whether the version is there
      if (ended.kind !== 'refused') await Promise.all([load(), reloadOverview()]);
    } finally {
      sending.current = false;
      setBackupBusy(false);
    }
  };

  const path = detail ? archivePath(detail) : 'unknown';
  const exportPending = approvals.filter(a => a.action === 'export' && (a.status === 'pending' || a.status === 'approved'));
  const accessNeeded = detail !== null && (
    summary.capability.state !== 'available'
    || detail.sshPin?.state === 'pending' || detail.sshPin?.state === 'mismatch'
    || (detail.acl?.offerable.length ?? 0) > 0
    || isAccessFailure(summary.errorClass, summary.errorReason)
    || isTransportFailure(summary.errorReason));
  const st = routerViewState(summary);
  const newest = versions ? latestVersion(versions) : null;
  const partial = st === 'partial'
    ? partialInfo(summary.errorClass, newest?.status === 'partial' ? newest.warnings : [])
    : null;

  return (
    <div className="cfg-stack">
      <div className="diag-detail__bar">
        <button type="button" className="diag-btn cfg-btn" onClick={onBack}>← Alle Router</button>
        <button type="button" className="diag-btn cfg-btn" onClick={() => { void load(); void reloadOverview(); }}>Aktualisieren</button>
      </div>
      <div className="diag-detail__head">
        <span className="diag-detail__title">{summary.name}</span>
        {st === 'running' ? <Spinner text="Backup läuft …" /> : <Badge tone={st === 'drift' ? DRIFT_TONE[driftRisk(summary.drift)] : STATE_TONE[st]}>{ROUTER_STATE_LABEL[st]}</Badge>}
        <RiskBadge risk={routerRisk(summary, now) === 'none' ? null : routerRisk(summary, now)} />
      </div>

      {!enabled && <Notice tone="info">{OPTION_HINT}</Notice>}
      {path === 'uci_only' && (
        <Notice tone="warn">
          <strong>Nur UCI-Snapshot.</strong> Dieser Router liefert kein Vollarchiv (weder cgi-io noch SSH). Gesichert wird
          nur die UCI-Konfiguration; eine Wiederherstellung über LuCI oder sysupgrade ist damit nicht möglich.
        </Notice>
      )}
      {st === 'failed' && (
        <Notice tone="error">
          {failureText(summary.errorClass, summary.errorReason)}
          <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={backupLocked} onClick={() => void backupNow()}>
            Erneut versuchen
          </button>
        </Notice>
      )}
      {partial && (
        <Notice tone="warn">
          {partial.classText}
          {partial.reasons.length > 0 && (
            <ul className="cfg-list">{partial.reasons.map(r => <li key={r}>{r}</li>)}</ul>
          )}
          {partial.nextSteps.map(s => <div key={s}><strong>Nächster Schritt:</strong> {s}</div>)}
        </Notice>
      )}

      <div className="diag-facts">
        <Fact name="Letztes Backup" value={lastBackupText(summary, now)} />
        <Fact name="Versionen" value={String(summary.versions)} />
        <Fact name="OpenWrt" value={summary.openwrtVersion ?? '–'} />
        <Fact name="Zeitplan" value={summary.schedule
          ? `${label(SCHEDULE_LABEL, summary.schedule.mode)}${summary.schedule.time ? ` ab ${summary.schedule.time}` : ''}` : '–'} />
        <Fact name="Nächster Lauf" value={formatTime(summary.schedule?.nextRunAt ?? null)} />
        <Fact name="Archivweg" value={path === 'archive' ? 'Vollarchiv' : path === 'uci_only' ? 'nur UCI-Snapshot' : path === 'none' ? 'keiner' : 'unbekannt'} />
      </div>

      <section className="cfg-section">
        <h3 className="cfg-section__title">Backup jetzt</h3>
        <div className="cfg-backup">
          <label className="diag-field diag-field--block cfg-backup__note">
            <span className="diag-field__label">Beschreibung (optional, höchstens 200 Zeichen)</span>
            <input value={note} maxLength={200} onChange={e => setNote(e.target.value)} placeholder="z. B. vor dem Firmware-Update" />
          </label>
          <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={backupLocked}
            onClick={() => void backupNow()}>
            Jetzt sichern
          </button>
        </div>
        {backupBusy && <Spinner text="Backup wird erstellt …" />}
        {waiting && <Spinner text="Auf dem Router läuft gerade ein anderer Vorgang; die Ansicht fragt alle 5 s nach (höchstens 5 min). Danach erneut sichern." />}
        <div role="status">
          {outcome?.kind === 'ok' && <Notice tone="ok">Der Router ist gesichert. Die neue Version ist bestätigt.</Notice>}
          {outcome?.kind === 'partial' && <Notice tone="warn">Nur ein Teil wurde gesichert. Die neue Version ist als unvollständig gespeichert.</Notice>}
          {outcome?.kind === 'failed' && <Notice tone="error">Die Sicherung ist fehlgeschlagen. Eine neue brauchbare Version gibt es nicht.</Notice>}
          {outcome?.kind === 'unclear' && (
            <Notice tone="warn">
              <span>{errorInfo(outcome.error).message}</span>
              <button type="button" className="diag-btn cfg-btn" onClick={() => { versionsTitle.current?.scrollIntoView(); versionsTitle.current?.focus(); }}>
                Versionsliste ansehen
              </button>
            </Notice>
          )}
        </div>
        {outcome?.kind === 'refused' && <ErrorBox error={outcome.error} />}
        {/* opened again during the wait: say why the button is locked */}
        {coolingDown && outcome === null && (
          <div className="cfg-hint">Die nächste Sicherung von Hand geht erst nach einer kurzen Wartezeit. Der Knopf wird dann von selbst wieder frei.</div>
        )}
      </section>

      {(accessNeeded || errors.detail !== undefined) && (
        <section className="cfg-section">
          <h3 className="cfg-section__title">Zugang</h3>
          <ErrorBox error={errors.detail} onRetry={() => void load()} />
          {detail && <ConfigAccessPanel api={api} detail={detail} approvals={approvals} readOnly={readOnly} enabled={enabled}
            rightsMissing={backupRightsMissing(detail, summary.errorClass, summary.errorReason)}
            onChanged={() => { void load(); void reloadOverview(); }} />}
        </section>
      )}

      <section className="cfg-section">
        <h3 className="cfg-section__title"><TermLabel text="Änderungen am Router" /></h3>
        <ErrorBox error={errors.drift} onRetry={() => void load()} />
        {drift === null && errors.drift === undefined ? <Skeleton rows={2} /> : (
          <ConfigDriftPanel api={api} routerId={rid} drift={drift} summary={summary.drift} enabled={enabled} readOnly={readOnly}
            onChanged={d => { order.written(); setDrift(d); void reloadOverview(); }}
            onShowDiff={from => setDiffReq({ from, to: 'live', seq: Date.now() })} />
        )}
      </section>

      {(exportPending.length > 0 || errors.approvals !== undefined) && (
        <section className="cfg-section">
          <h3 className="cfg-section__title">Offene Freigaben</h3>
          <ErrorBox error={errors.approvals} onRetry={() => void load()} />
          <ul className="cfg-list">
            {exportPending.map(a => {
              const v = versions?.find(x => x.backupId === a.subjectId);
              const foreign = isForeignExport(a);
              return (
                <li key={a.approvalId} className="cfg-approval">
                  <span>
                    {label(APPROVAL_ACTION_LABEL, a.action)} · {label(APPROVAL_STATUS_LABEL, a.status)} · bis {formatTime(a.expiresAt)}
                    {foreign && <> · von einem anderen Administrator</>}
                  </span>
                  {v && !(foreign && a.status === 'approved') && (
                    <button type="button" className="diag-btn cfg-btn" onClick={() => setModal({ kind: 'export', version: v, resume: a })}>
                      {foreign ? 'Ansehen und entscheiden' : 'Fortsetzen'}
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <section className="cfg-section">
        <h3 className="cfg-section__title" ref={versionsTitle} tabIndex={-1}>Versionen</h3>
        {versions === null ? <ErrorBox error={errors.versions} onRetry={() => void load()} />
          : errors.versions !== undefined && <StaleNote error={errors.versions} readAt={versionsAt} onRetry={() => void load()} />}
        {versions === null && errors.versions === undefined && <Skeleton rows={4} />}
        {versions !== null && versions.length === 0 && (
          <div className="cfg-empty">
            Noch keine Versionen gespeichert.
            {enabled && !readOnly && (
              <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={backupLocked}
                onClick={() => void backupNow()}>
                Jetzt sichern
              </button>
            )}
          </div>
        )}
        {versions !== null && versions.length > 0 && (
          <ConfigVersionList api={api} versions={versions} marked={marked} now={now} readOnly={readOnly} enabled={enabled}
            onChanged={noted}
            onExport={v => setModal({ kind: 'export', version: v })}
            onRestore={v => setModal({ kind: 'restore', version: v })}
            onCompare={(from, to) => setDiffReq({ from, to, seq: Date.now() })}
            onNote={v => setModal({ kind: 'note', version: v })}
            onDelete={v => setModal({ kind: 'delete', version: v })} />
        )}
      </section>

      {versions !== null && versions.length > 0 && (
        <section className="cfg-section" id="cfg-diff">
          <h3 className="cfg-section__title">Vergleich</h3>
          <ConfigDiffView api={api} routerId={rid} versions={versions} request={diffReq} />
        </section>
      )}

      {modal?.kind === 'export' && (
        <ConfigApprovalDialog api={api} version={modal.version} resume={modal.resume ?? null} readOnly={readOnly}
          onClose={() => { setModal(null); void load(); }} />
      )}
      {modal?.kind === 'restore' && versions && (
        <ConfigRestoreCheck api={api} versions={versions} initialBackupId={modal.version.backupId}
          routerName={summary.name} readOnly={readOnly} onClose={() => { setModal(null); void load(); }} />
      )}
      {modal?.kind === 'note' && (
        <ConfigNoteDialog api={api} version={modal.version} routerName={summary.name} onClose={() => setModal(null)}
          onSaved={nv => {
            noted(nv);
            setModal(null);
          }} />
      )}
      {modal?.kind === 'delete' && (
        <ConfigDeleteDialog api={api} version={modal.version} routerName={summary.name} onClose={() => setModal(null)}
          onDeleted={() => { setModal(null); void load(); void reloadOverview(); }} />
      )}
    </div>
  );
}

function Fact({ name, value }: { name: string; value: string }) {
  return (
    <div className="diag-fact">
      <span className="diag-fact__label"><TermLabel text={name} /></span>
      <span className="diag-fact__value">{value}</span>
    </div>
  );
}

// ── Tab root ─────────────────────────────────────────────────────────────

/** The router an entry from another tab names (1.52.0), else null. */
export function entryRouter(entry: EnterpriseEntry | null): string | null {
  return entry && entry.routerId ? entry.routerId : null;
}

/** The version that entry names, else null. */
export function entryVersion(entry: EnterpriseEntry | null): string | null {
  return entry && entry.routerId && entry.versionId ? entry.versionId : null;
}

export function ConfigManagerView({ api }: { api: ConfigApi }) {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [readAt, setReadAt] = useState<number | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  // an entry from another tab (the Time Machine) opens the router of a version; without one: as always
  const [selected, setSelected] = useState<string | null>(() => entryRouter(peekEnterpriseEntry('config')));
  const [marked, setMarked] = useState<string | null>(() => entryVersion(peekEnterpriseEntry('config')));
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => clearEnterpriseEntry('config'), []);

  const order = useReadOrder();
  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const o = await api.overview();
      if (!turn.take()) return;
      setOverview(o);
      setReadAt(Date.now());
      setError(null);
    } catch (e) {
      if (!turn.overtaken()) setError(e);
    } finally {
      setNow(Date.now());
      setLoading(false);
    }
  }, [api, order]);

  useEffect(() => { void load(); }, [load]);

  const anyRunning = overview?.routers.some(r => r.running) ?? false;
  // In the detail the detail view polls itself; the list polls only while shown.
  useBoundedPoll(anyRunning && selected === null, () => { void load(); });

  const readOnly = overview !== null && overview.provider !== null && overview.provider !== 'config_manager';
  const conflict = errorInfo(error).kind === 'conflict';
  const summary = overview?.routers.find(r => r.routerId === selected) ?? null;

  // A router opens under the finger: a second quick tap must not press "Jetzt sichern".
  const secondTap = useSecondTap();

  return (
    <div className="cfg" onClickCapture={secondTap}>
      <style>{configCSS}</style>
      <div className="cfg-header">
        <span className="view-title">Configuration Manager</span>
        {overview && overview.pendingApprovals > 0 && (
          <Badge tone="warn">{overview.pendingApprovals} offene Freigabe{overview.pendingApprovals === 1 ? '' : 'n'}</Badge>
        )}
        {/* The router detail has its own "Aktualisieren" (detail and list);
            a second one here showed two buttons on top of each other. */}
        {!(overview && summary) && (
          <button type="button" className="diag-btn cfg-btn cfg-header__refresh" disabled={loading}
            onClick={() => { setLoading(true); void load(); }}>
            Aktualisieren
          </button>
        )}
      </div>

      {(readOnly || conflict) && (
        <Notice tone="warn">
          <strong>Fremdes Backup-Modul.</strong> Ein anderes Modul ist beim Enterprise Core angemeldet. Diese Ansicht ist nur
          lesbar; Aktionen sind gesperrt.
        </Notice>
      )}
      {error !== null && !conflict && (overview === null
        ? <GlobalError error={error} onRetry={() => { setLoading(true); void load(); }} />
        : <StaleNote error={error} readAt={readAt} onRetry={() => void load()} />)}

      {loading && overview === null && <Skeleton rows={5} />}

      {overview && overview.routers.length === 0 && (
        <div className="cfg-empty">Keine Router eingerichtet. Router werden über die OpenWrt-Router-Integration hinzugefügt.</div>
      )}

      {overview && summary && (
        <RouterDetailView key={summary.routerId} api={api} summary={summary} marked={marked} fleetBusy={anyRunning} now={now} readOnly={readOnly}
          onBack={() => { setSelected(null); setMarked(null); }} reloadOverview={load} />
      )}
      {overview && !summary && overview.routers.length > 0 && (
        <>
          <div className="cfg-hint">
            Gesichert wird die Router-Konfiguration in Home Assistant. Ein Archiv enthält alle Router-Geheimnisse und liegt ohne
            Verschlüsselung im Klartext; Export und Wiederherstellung brauchen eine ausdrückliche Bestätigung.
          </div>
          <RouterList api={api} routers={overview.routers} now={now} readOnly={readOnly} onOpen={setSelected} onChanged={load} />
          {overview.routers.length > 1 && (
            <section className="cfg-section">
              <h3 className="cfg-section__title">Router vergleichen</h3>
              <ConfigRouterCompare api={api} routers={overview.routers} />
            </section>
          )}
          <section className="cfg-section">
            <h3 className="cfg-section__title"><TermLabel text="Archiv-Verschlüsselung" /></h3>
            <ConfigEncryption api={api} readOnly={readOnly} />
          </section>
        </>
      )}
    </div>
  );
}
