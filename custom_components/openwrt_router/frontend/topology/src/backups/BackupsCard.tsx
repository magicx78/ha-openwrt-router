/**
 * BackupsCard — the stored router backups in the view "Einfach": are all
 * routers backed up, what is stored, describe and delete a backup, compare
 * two routers, encrypt. Same client and dialogs as the tab "Konfiguration".
 * For administrators only; restoring stays in "Experte".
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import configCSS from '../enterprise/config/config.css?inline';
import type { ConfigApi, Overview, RouterSummary, Version } from '../enterprise/config/configTypes';
import { backupLockedUntil } from '../enterprise/config/backupLock';
import { orderBackup, type BackupOutcome } from '../enterprise/config/backupOrder';
import { useBackupLock } from '../enterprise/config/useBackupLock';
import { REASON_LABEL, errorInfo, formatClock, formatRelative, formatTime, label } from '../enterprise/config/configLogic';
import { backupHeadline } from '../enterprise/config/configArchive';
import { ConfigEncryption } from '../enterprise/config/ConfigEncryption';
import { ConfigRouterCompare } from '../enterprise/config/ConfigRouterCompare';
import { ConfigDeleteDialog, ConfigNoteDialog } from '../enterprise/config/ConfigVersionDialogs';
import { ErrorBox, StaleNote } from '../enterprise/config/configUi';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
/** Plain words where the expert label is a technical term. */
const SIMPLE_REASON: Record<string, string> = {
  ...REASON_LABEL, manual: 'Von Hand', scheduled: 'Von selbst', drift: 'Nach einer Änderung am Router', release_change: 'Nach einem OpenWrt-Update',
};
const SHOWN = 5;
const LIMIT = 50;

function Backups({ api, router, onChanged }: { api: ConfigApi; router: RouterSummary; onChanged: () => void }) {
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [readAt, setReadAt] = useState<number | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [all, setAll] = useState(false);
  const [dialog, setDialog] = useState<{ kind: 'note' | 'delete'; version: Version } | null>(null);
  // an answer asked before a change must not undo it
  const order = useReadOrder();
  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.versions(router.routerId, { limit: LIMIT });
      if (!turn.take()) return;
      setVersions(next);
      setReadAt(Date.now());
      setError(null);
    } catch (e) {
      if (!turn.overtaken()) setError(e);
    }
  }, [api, router.routerId, order]);
  useEffect(() => { void load(); }, [load, router.versions, router.lastBackupAt]);

  const shown = all ? versions ?? [] : (versions ?? []).slice(0, SHOWN);
  return (
    <div className="backups-list">
      {versions === null ? <ErrorBox error={error} onRetry={() => void load()} />
        : error !== null && <StaleNote error={error} readAt={readAt} onRetry={() => void load()} />}
      {versions === null && error === null && <div className="simple-note" role="status">Wird geladen …</div>}
      {versions?.length === 0 && <div className="simple-note">Noch keine Sicherung gespeichert.</div>}
      <ul className="simple-list">
        {shown.map(v => (
          <li key={v.backupId} className="backups-item">
            <span className="simple-device__text">
              <span className="simple-device__name">{formatTime(v.createdAt)}</span>
              <span className="simple-device__sub">
                {label(SIMPLE_REASON, v.reason)}
                {v.status !== 'ok' && ' · unvollständig'}
                {v.protected && ' · geschützt'}
                {v.encrypted && ' · verschlüsselt'}
              </span>
              {v.note && <span className="backups-item__note">{v.note}</span>}
            </span>
            <span className="backups-item__actions">
              <button type="button" className="simple-link" onClick={() => setDialog({ kind: 'note', version: v })}>Beschreiben</button>
              {!v.protected && (
                <button type="button" className="simple-link" onClick={() => setDialog({ kind: 'delete', version: v })}>Löschen</button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {versions !== null && versions.length > SHOWN && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : versions.length >= LIMIT ? `Die neuesten ${LIMIT} anzeigen` : `Alle ${versions.length} anzeigen`}
        </button>
      )}
      {dialog?.kind === 'note' && (
        <ConfigNoteDialog api={api} version={dialog.version} routerName={router.name} onClose={() => setDialog(null)}
          onSaved={nv => {
            order.written();
            setVersions(prev => (prev ?? []).map(x => (x.backupId === nv.backupId ? nv : x)));
            setDialog(null);
          }} />
      )}
      {dialog?.kind === 'delete' && (
        <ConfigDeleteDialog api={api} version={dialog.version} routerName={router.name} onClose={() => setDialog(null)}
          onDeleted={() => { setDialog(null); void load(); onChanged(); }} />
      )}
    </div>
  );
}

/** A router without a confirmed new backup, and why. */
export interface BackupOpen {
  router: RouterSummary;
  kind: Exclude<BackupOutcome['kind'], 'ok'>;
  message: string;
  /** kind "wait": when it goes again (ms). */
  until?: number;
}
/** `done` counts confirmed new versions only. */
export interface BackupRun { done: number; open: BackupOpen[] }

function openMessage(outcome: Exclude<BackupOutcome, { kind: 'ok' }>): string {
  if (outcome.kind === 'refused') return errorInfo(outcome.error).message;
  if (outcome.kind === 'wait') return `Zu früh nach der letzten Sicherung von Hand. Wieder möglich ab ${formatClock(outcome.until)}.`;
  if (outcome.kind === 'unclear') return 'Die Sicherung ist nicht bestätigt. Vielleicht ist sie trotzdem da. Bitte prüfe die Versionsliste, bevor du noch einmal sicherst.';
  return outcome.kind === 'partial'
    ? 'Nur ein Teil wurde gesichert. Warum, steht in „Experte“ unter „Konfiguration“.'
    : 'Die Sicherung ist fehlgeschlagen. Warum, steht in „Experte“ unter „Konfiguration“.';
}

/** Backs up one router after the other: Home Assistant runs only one backup at a time. */
export async function backupAll(
  api: Pick<ConfigApi, 'backup'>, routers: readonly RouterSummary[], onRouter: (index: number) => void, clock: () => number = Date.now,
): Promise<BackupRun> {
  const run: BackupRun = { done: 0, open: [] };
  for (const [i, router] of routers.entries()) {
    onRouter(i);
    const outcome = await orderBackup(api, router.routerId, undefined, clock);
    if (outcome.kind === 'ok') run.done += 1;
    else run.open.push({ router, kind: outcome.kind, message: openMessage(outcome), ...(outcome.kind === 'wait' ? { until: outcome.until } : {}) });
  }
  return run;
}

/** What "Die fehlenden noch einmal sichern" sends: never an unclear one, its backup may be there already. */
export const missingRouters = (run: BackupRun): RouterSummary[] => run.open.filter(o => o.kind !== 'unclear').map(o => o.router);

/** The result after only `sent` were repeated: what stayed open for the others stays on the screen. */
export function mergeRuns(before: BackupRun, sent: readonly RouterSummary[], next: BackupRun): BackupRun {
  const ids = new Set(sent.map(r => r.routerId));
  return { done: before.done + next.done, open: [...before.open.filter(o => !ids.has(o.router.routerId)), ...next.open] };
}

function BackupNow({ api, routers, onChanged, onLook }: {
  api: ConfigApi; routers: readonly RouterSummary[]; onChanged: () => void; onLook: (routerId: string) => void;
}) {
  // The list a run started with: the overview may reload in the middle.
  const [at, setAt] = useState<{ index: number; list: readonly RouterSummary[] } | null>(null);
  const [run, setRun] = useState<BackupRun | null>(null);
  const lockedUntil = useBackupLock(api);
  const sending = useRef(false);
  const missing = run ? missingRouters(run) : [];
  const next = missing.length > 0 ? missing : routers;
  const ready = next.some(r => lockedUntil(r.routerId) === null);
  // waiting since before this card was opened, for example after "Experte"
  const waiting = routers.filter(r => lockedUntil(r.routerId) !== null && !run?.open.some(o => o.router.routerId === r.routerId));
  const start = async () => {
    if (sending.current || !next.some(r => backupLockedUntil(api, r.routerId, Date.now()) === null)) return;
    sending.current = true;
    const before = missing.length > 0 ? run : null;
    setRun(null);
    try {
      const result = await backupAll(api, next, index => setAt({ index, list: next }));
      setRun(before ? mergeRuns(before, next, result) : result);
    } finally {
      sending.current = false;
      setAt(null);
    }
    onChanged();
  };
  return (
    <div className="backups-now">
      <button type="button" className="simple-link btn-go" disabled={at !== null || !ready} onClick={() => void start()}>
        {at !== null ? 'Wird gesichert …' : missing.length > 0 ? 'Die fehlenden noch einmal sichern' : routers.length === 1 ? 'Jetzt sichern' : 'Alle Router jetzt sichern'}
      </button>
      <div role="status">
        {at !== null && <p className="simple-note">Router {at.index + 1} von {at.list.length}: {at.list[at.index].name}. Internet und WLAN laufen weiter.</p>}
        {at === null && waiting.length > 0 && (
          <ul className="backups-now__failed">
            {waiting.map(r => <li key={r.routerId}><strong>{r.name}:</strong> Die nächste Sicherung von Hand geht erst ab {formatClock(lockedUntil(r.routerId) ?? 0)}.</li>)}
          </ul>
        )}
        {run && run.open.length === 0 && <p className="simple-note">✓ {run.done === 1 ? 'Der Router ist gesichert.' : `${run.done} Router sind gesichert.`}</p>}
        {run && run.open.length > 0 && (
          <>
            <p className="simple-note">! {run.done} von {run.done + run.open.length} Routern neu gesichert und bestätigt. Noch offen:</p>
            <ul className="backups-now__failed">
              {run.open.map(o => (
                <li key={o.router.routerId}>
                  <strong>{o.router.name}:</strong> {o.kind === 'wait' && lockedUntil(o.router.routerId) === null ? 'Die Wartezeit ist vorbei, die Sicherung geht jetzt wieder.' : o.message}
                  {o.kind === 'unclear' && <> <button type="button" className="simple-link" onClick={() => onLook(o.router.routerId)}>Versionsliste ansehen</button></>}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}

/** A <details> whose content is mounted (and loaded) only while it is open. */
function Fold({ className, summary, look = 0, children }: {
  className: string; summary: React.ReactNode; children: () => React.ReactNode;
  /** Counts up when something else on the card leads here: open, scroll to it, focus it. */
  look?: number;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    if (look === 0) return;
    setOpen(true);
    ref.current?.scrollIntoView({ block: 'nearest' });
    ref.current?.querySelector('summary')?.focus();
  }, [look]);
  return (
    <details ref={ref} className={className} open={open} onToggle={e => setOpen(e.currentTarget.open)}>
      <summary>{summary}</summary>
      {open && children()}
    </details>
  );
}

export function BackupsCard({ api, initial = null }: { api: ConfigApi; initial?: Overview | null }) {
  const [overview, setOverview] = useState<Overview | null>(initial);
  const [readAt, setReadAt] = useState<number | null>(null);
  const [look, setLook] = useState<{ routerId: string; n: number } | null>(null);
  const [error, setError] = useState<unknown>(null);
  // reloaded after a change: the answer asked before it must not come last
  const order = useReadOrder();
  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.overview();
      if (!turn.take()) return;
      setOverview(next);
      setReadAt(Date.now());
      setError(null);
    } catch (e) {
      if (!turn.overtaken()) setError(e);
    }
  }, [api, order]);
  useEffect(() => { void load(); }, [load]);

  const info = error !== null ? errorInfo(error) : null;
  // Not for this user, or another module keeps the backups: the card is simply not there.
  if (overview === null && (info?.kind === 'forbidden' || info?.kind === 'conflict')) return null;
  if (overview !== null && (overview.routers.length === 0 || (overview.provider !== null && overview.provider !== 'config_manager'))) return null;
  const head = overview && backupHeadline(overview);
  // Stored backups stay reachable when the option was switched off later.
  const routers = overview?.routers.filter(r => r.enabled || r.versions > 0) ?? [];
  const active = routers.filter(r => r.enabled);
  const now = Date.now();
  return (
    <section className="simple-card backups">
      <style>{configCSS}</style>
      <h2>Router-Sicherungen</h2>
      {overview === null && error === null && <div className="simple-note" role="status">Wird geladen …</div>}
      {overview === null ? <ErrorBox error={error} onRetry={() => void load()} />
        : error !== null && <StaleNote error={error} readAt={readAt} onRetry={() => void load()} />}
      {head && (
        <div className={`backups-head simple-tone--${head.tone}`}>
          <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
          <div>
            <div className="backups-head__title">{head.title}</div>
            <div className="backups-head__text">{head.text}</div>
          </div>
        </div>
      )}
      {routers.length > 0 && (
        <>
          <p className="simple-note">Eine Sicherung merkt sich alle Einstellungen eines Routers. Sie liegt in Home Assistant, nicht auf dem Router.</p>
          {active.length > 0 && <BackupNow api={api} routers={active} onChanged={() => void load()}
            onLook={routerId => setLook(l => ({ routerId, n: (l?.n ?? 0) + 1 }))} />}
          <ul className="simple-list">
            {routers.map(r => (
              <li key={r.routerId}>
                <Fold className="simple-device" look={look?.routerId === r.routerId ? look.n : 0} summary={(
                  <span className="simple-device__text">
                    <span className="simple-device__name">{r.name}</span>
                    <span className="simple-device__sub">
                      {r.versions === 0 ? 'Noch keine Sicherung' : `${r.versions === 1 ? '1 Sicherung' : `${r.versions} Sicherungen`}, zuletzt ${formatRelative(r.lastSuccessAt, now)}`}
                      {!r.enabled && ' · ausgeschaltet'}
                    </span>
                  </span>
                )}>
                  {() => <Backups api={api} router={r} onChanged={() => void load()} />}
                </Fold>
              </li>
            ))}
          </ul>
          <Fold className="simple-help" summary="Zwei Router vergleichen">
            {() => <ConfigRouterCompare api={api} routers={overview?.routers ?? []} />}
          </Fold>
          <Fold className="simple-help" summary="Sicherungen verschlüsseln">
            {() => <ConfigEncryption api={api} />}
          </Fold>
          <p className="simple-note">Herunterladen und Wiederherstellen stehen in der Ansicht „Experte“ unter Enterprise, „Konfiguration“.</p>
        </>
      )}
    </section>
  );
}
