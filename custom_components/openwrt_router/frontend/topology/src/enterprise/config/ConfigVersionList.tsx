/**
 * ConfigVersionList — backup timeline (last 30 days) and version history:
 * time, type, size, short checksum, reason, validation, note, protection.
 * Per version: validate (R6), protect / unprotect (R7), export, restore
 * check, compare with the live state, describe (R21), delete (R22; both also
 * while the option is off). Table on wide screens, cards below
 * 600 px (config.css).
 */

import React, { useEffect, useRef, useState } from 'react';
import type { ConfigApi, Version } from './configTypes';
import {
  ACTOR_LABEL,
  OPTION_HINT,
  REASON_LABEL,
  TYPE_LABEL,
  VALIDATION_LABEL,
  VERSION_STATUS_LABEL,
  formatBytes,
  formatTime,
  label,
  shortHash,
  restorableVersions,
  timelinePoints,
  versionActionLocks,
  versionWarningText,
} from './configLogic.ts';
import { ArchiveError } from './ConfigUnlock';
import { Badge, Notice } from './configUi';

const VALIDATION_TONE: Record<string, string> = {
  ok: 'ok', valid: 'ok', unverified: 'muted', invalid: 'critical', corrupt: 'critical', missing: 'critical',
};

function Timeline({ versions, now }: { versions: readonly Version[]; now: number }) {
  const points = timelinePoints(versions, now, 30);
  return (
    <div className="cfg-timeline" aria-label="Backups der letzten 30 Tage">
      <div className="cfg-timeline__track">
        {points.map(p => (
          <span key={p.backupId} className={`cfg-timeline__dot cfg-timeline__dot--${p.status}${p.reason === 'manual' ? ' cfg-timeline__dot--manual' : ''}`}
            style={{ left: `${(p.pos * 100).toFixed(2)}%` }}
            title={`${formatTime(p.createdAt)} · ${label(REASON_LABEL, p.reason)} · ${label(VERSION_STATUS_LABEL, p.status)}`} />
        ))}
      </div>
      <div className="stab-axis"><span>vor 30 Tagen</span><span>heute</span></div>
    </div>
  );
}

export function ConfigVersionList({ api, versions, marked = null, now, readOnly, enabled, onChanged, onExport, onRestore, onCompare, onNote, onDelete }: {
  api: ConfigApi;
  versions: readonly Version[];
  /** Version to scroll to and to point out (opened from the Time Machine). */
  marked?: string | null;
  now: number;
  readOnly: boolean;
  enabled: boolean;
  onChanged: (v: Version) => void;
  onExport: (v: Version) => void;
  onRestore: (v: Version) => void;
  onCompare: (from: string, to: string) => void;
  onNote: (v: Version) => void;
  onDelete: (v: Version) => void;
}) {
  const markedRow = useRef<HTMLDivElement>(null);
  useEffect(() => { markedRow.current?.scrollIntoView?.({ block: 'center' }); }, [marked]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<{ id: string; error: unknown } | null>(null);
  const restorable = new Set(restorableVersions(versions).map(v => v.backupId));
  const locks = versionActionLocks({ enabled });
  const offTitle = enabled ? undefined : OPTION_HINT;

  const act = async (v: Version, fn: () => Promise<Version>) => {
    setBusy(v.backupId);
    setError(null);
    try {
      onChanged(await fn());
    } catch (e) {
      setError({ id: v.backupId, error: e });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="cfg-stack">
      <Timeline versions={versions} now={now} />
      {!enabled && (
        <Notice tone="info">Prüfen, Schützen, Export und Wiederherstellen sind gesperrt. {OPTION_HINT}</Notice>
      )}
      <div className="cfg-versions" role="table" aria-label="Versionen">
        <div className="cfg-vrow cfg-vrow--head" role="row">
          <span role="columnheader">Zeit</span>
          <span role="columnheader">Typ / Grund</span>
          <span role="columnheader">Größe</span>
          <span role="columnheader">Prüfsumme</span>
          <span role="columnheader">Prüfung</span>
          <span role="columnheader">Beschreibung</span>
          <span role="columnheader">Aktionen</span>
        </div>
        {versions.map(v => {
          const working = busy === v.backupId;
          return (
            <div key={v.backupId} ref={v.backupId === marked ? markedRow : undefined}
              className={`cfg-vrow cfg-vrow--${v.status}${v.backupId === marked ? ' cfg-vrow--marked' : ''}`} role="row">
              <span role="cell" className="cfg-vrow__time">
                <b>{formatTime(v.createdAt)}</b>
                {v.backupId === marked && <Badge tone="info">aus der Zeitreise</Badge>}
                {v.lastSeenAt && v.lastSeenAt !== v.createdAt && (
                  <span className="diag-table__meta">zuletzt gleich: {formatTime(v.lastSeenAt)}</span>
                )}
                {v.status !== 'ok' && <Badge tone={v.status === 'failed' ? 'critical' : 'warn'}>{label(VERSION_STATUS_LABEL, v.status)}</Badge>}
              </span>
              <span role="cell">
                {label(TYPE_LABEL, v.backupType)}
                <span className="diag-table__meta">
                  {label(REASON_LABEL, v.reason)}
                  {v.createdBy && ` · ${v.createdBy.mine ? 'von dir' : label(ACTOR_LABEL, v.createdBy.kind)}`}
                  {v.openwrtVersion && ` · OpenWrt ${v.openwrtVersion}`}
                </span>
              </span>
              <span role="cell" className="cfg-vrow__num">
                {formatBytes(v.sizeBytes)}
                {v.encrypted && <Badge tone="ok">verschlüsselt</Badge>}
              </span>
              <span role="cell" className="diag-mono" title={v.sha256 ?? undefined}>{shortHash(v.sha256)}</span>
              <span role="cell">
                <Badge tone={VALIDATION_TONE[v.validation.state] ?? 'muted'}>{label(VALIDATION_LABEL, v.validation.state)}</Badge>
                {v.validation.checkedAt && <span className="diag-table__meta">{formatTime(v.validation.checkedAt)}</span>}
              </span>
              <span role="cell" className="cfg-vrow__note">
                {v.protected && <Badge tone="info">Geschützt</Badge>}
                {v.note ? <span>{v.note}</span> : <span className="diag-muted">–</span>}
                {v.warnings.map(w => <span key={w} className="diag-table__meta cfg-text-warn">{versionWarningText(w)}</span>)}
              </span>
              <span role="cell" className="cfg-vrow__actions">
                <button type="button" className="diag-btn cfg-btn" disabled={working || readOnly || locks.validate || v.status === 'failed'}
                  title={offTitle} onClick={() => void act(v, () => api.validate(v.backupId))}>
                  Prüfen
                </button>
                <button type="button" className="diag-btn cfg-btn" disabled={working || readOnly || locks.protect}
                  aria-pressed={v.protected} title={offTitle}
                  onClick={() => void act(v, () => api.protect(v.backupId, !v.protected))}>
                  {v.protected ? 'Schutz aufheben' : 'Schützen'}
                </button>
                <button type="button" className="diag-btn cfg-btn" disabled={working || locks.export || v.status === 'failed' || v.artifacts.length === 0}
                  title={offTitle} onClick={() => onExport(v)}>
                  Export
                </button>
                <button type="button" className="diag-btn cfg-btn" disabled={working || !restorable.has(v.backupId) || !enabled}
                  title={restorable.has(v.backupId) ? undefined : 'Nur Versionen mit Archiv lassen sich wiederherstellen'}
                  onClick={() => onRestore(v)}>
                  Wiederherstellen …
                </button>
                <button type="button" className="diag-btn cfg-btn" disabled={working || v.status === 'failed'}
                  onClick={() => onCompare(v.backupId, 'live')}>
                  Mit aktuell vergleichen
                </button>
                <button type="button" className="diag-btn cfg-btn" disabled={working || readOnly} onClick={() => onNote(v)}>
                  Beschreiben …
                </button>
                <button type="button" className="diag-btn cfg-btn cfg-btn--danger" disabled={working || readOnly || v.protected}
                  title={v.protected ? 'Geschützt: zum Löschen zuerst den Schutz aufheben' : undefined} onClick={() => onDelete(v)}>
                  Löschen …
                </button>
              </span>
              {error?.id === v.backupId && (
                <div className="cfg-vrow__error">
                  <ArchiveError api={api} error={error.error} onUnlocked={() => void act(v, () => api.validate(v.backupId))} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
