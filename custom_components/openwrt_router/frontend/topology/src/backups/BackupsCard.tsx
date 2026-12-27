/**
 * BackupsCard — the stored router backups in the view "Einfach": are all
 * routers backed up, what is stored, describe and delete a backup, compare
 * two routers, encrypt. Same client and dialogs as the tab "Konfiguration".
 * For administrators only; backups are never started or restored here.
 */

import React, { useCallback, useEffect, useState } from 'react';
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
  const load = useCallback(async () => {
    try {
      setVersions(await api.versions(router.routerId, { limit: LIMIT }));
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, [api, router.routerId]);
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
  const load = useCallback(async () => {
    try {
      setOverview(await api.overview());
      setError(null);
    } catch (e) {
      setError(e);
    }
  }, [api]);
  useEffect(() => { void load(); }, [load]);

  const info = error !== null ? errorInfo(error) : null;
  // Not for this user, or another module keeps the backups: the card is simply not there.
  if (overview === null && (info?.kind === 'forbidden' || info?.kind === 'conflict')) return null;
  if (overview !== null && (overview.routers.length === 0 || (overview.provider !== null && overview.provider !== 'config_manager'))) return null;
  const head = overview && backupHeadline(overview);
  // Stored backups stay reachable when the option was switched off later.
  const routers = overview?.routers.filter(r => r.enabled || r.versions > 0) ?? [];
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
          <p className="simple-note">Sichern, herunterladen und Wiederherstellen stehen in der Ansicht „Experte“ unter Enterprise, „Konfiguration“.</p>
        </>
      )}
    </section>
  );
}
