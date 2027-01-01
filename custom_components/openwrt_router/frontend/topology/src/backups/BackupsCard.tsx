/**
 * BackupsCard — the stored router backups in the view "Einfach": are all
 * routers backed up, what is stored, describe and delete a backup, compare
 * two routers, encrypt. Same client and dialogs as the tab "Konfiguration".
 * For administrators only; restoring stays in "Experte".
 */

import React, { useCallback, useEffect, useState } from 'react';
import { useReadOrder } from '../brand/useLatestRead';
import configCSS from '../enterprise/config/config.css?inline';
import type { ConfigApi, Overview, RouterSummary, Version } from '../enterprise/config/configTypes';
import { REASON_LABEL, errorInfo, formatRelative, formatTime, label } from '../enterprise/config/configLogic';
import { backupHeadline } from '../enterprise/config/configArchive';
import { ConfigEncryption } from '../enterprise/config/ConfigEncryption';
import { ConfigRouterCompare } from '../enterprise/config/ConfigRouterCompare';
import { ConfigDeleteDialog, ConfigNoteDialog } from '../enterprise/config/ConfigVersionDialogs';
import { ErrorBox } from '../enterprise/config/configUi';

const SIGN = { ok: '✓', warn: '!', bad: '✕', unknown: '?' } as const;
/** Plain words where the expert label is a technical term. */
const SIMPLE_REASON: Record<string, string> = {
  ...REASON_LABEL, manual: 'Von Hand', scheduled: 'Von selbst', drift: 'Nach einer Änderung am Router', release_change: 'Nach einem OpenWrt-Update',
};
const SHOWN = 5;
const LIMIT = 50;

function Backups({ api, router, onChanged }: { api: ConfigApi; router: RouterSummary; onChanged: () => void }) {
  const [versions, setVersions] = useState<Version[] | null>(null);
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
      setError(null);
    } catch (e) {
      if (!turn.overtaken()) setError(e);
    }
  }, [api, router.routerId, order]);
  useEffect(() => { void load(); }, [load, router.versions, router.lastBackupAt]);

  const shown = all ? versions ?? [] : (versions ?? []).slice(0, SHOWN);
  return (
    <div className="backups-list">
      <ErrorBox error={error} onRetry={() => void load()} />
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

export interface BackupRun { done: number; failed: Array<{ router: RouterSummary; message: string }> }

/** Backs up one router after the other: Home Assistant runs only one backup at a time. */
export async function backupAll(api: Pick<ConfigApi, 'backup'>, routers: readonly RouterSummary[], onRouter: (index: number) => void): Promise<BackupRun> {
  const run: BackupRun = { done: 0, failed: [] };
  for (const [i, r] of routers.entries()) {
    onRouter(i);
    try {
      const { status } = await api.backup(r.routerId);
      if (status === 'partial' || status === 'failed') run.failed.push({ router: r, message: 'Nur ein Teil wurde gesichert. Warum, steht in „Experte“ unter „Konfiguration“.' });
      else run.done += 1;
    } catch (e) {
      run.failed.push({ router: r, message: errorInfo(e).message });
    }
  }
  return run;
}

function BackupNow({ api, routers, onChanged }: { api: ConfigApi; routers: readonly RouterSummary[]; onChanged: () => void }) {
  // The list a run started with: the overview may reload in the middle.
  const [at, setAt] = useState<{ index: number; list: readonly RouterSummary[] } | null>(null);
  const [run, setRun] = useState<BackupRun | null>(null);
  const failed = run?.failed ?? [];
  const start = async (list: readonly RouterSummary[]) => {
    setRun(null);
    setRun(await backupAll(api, list, index => setAt({ index, list })));
    setAt(null);
    onChanged();
  };
  return (
    <div className="backups-now">
      <button type="button" className="simple-link btn-go" disabled={at !== null} onClick={() => void start(failed.length > 0 ? failed.map(f => f.router) : routers)}>
        {at !== null ? 'Wird gesichert …' : failed.length > 0 ? 'Die fehlenden noch einmal sichern' : routers.length === 1 ? 'Jetzt sichern' : 'Alle Router jetzt sichern'}
      </button>
      <div role="status">
        {at !== null && <p className="simple-note">Router {at.index + 1} von {at.list.length}: {at.list[at.index].name}. Internet und WLAN laufen weiter.</p>}
        {run && run.failed.length === 0 && <p className="simple-note">✓ {run.done === 1 ? 'Der Router ist gesichert.' : `${run.done} Router sind gesichert.`}</p>}
        {run && failed.length > 0 && (
          <>
            <p className="simple-note">! {run.done} von {run.done + failed.length} Routern neu gesichert. Hier hat es nicht geklappt:</p>
            <ul className="backups-now__failed">{failed.map(f => <li key={f.router.routerId}><strong>{f.router.name}:</strong> {f.message}</li>)}</ul>
          </>
        )}
      </div>
    </div>
  );
}

/** A <details> whose content is mounted (and loaded) only while it is open. */
function Fold({ className, summary, children }: { className: string; summary: React.ReactNode; children: () => React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <details className={className} open={open} onToggle={e => setOpen(e.currentTarget.open)}>
      <summary>{summary}</summary>
      {open && children()}
    </details>
  );
}

export function BackupsCard({ api, initial = null }: { api: ConfigApi; initial?: Overview | null }) {
  const [overview, setOverview] = useState<Overview | null>(initial);
  const [error, setError] = useState<unknown>(null);
  // reloaded after a change: the answer asked before it must not come last
  const order = useReadOrder();
  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.overview();
      if (!turn.take()) return;
      setOverview(next);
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
      {overview === null && <ErrorBox error={error} onRetry={() => void load()} />}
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
          {active.length > 0 && <BackupNow api={api} routers={active} onChanged={() => void load()} />}
          <ul className="simple-list">
            {routers.map(r => (
              <li key={r.routerId}>
                <Fold className="simple-device" summary={(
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
