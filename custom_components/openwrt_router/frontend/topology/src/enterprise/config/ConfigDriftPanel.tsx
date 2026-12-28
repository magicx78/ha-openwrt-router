/**
 * ConfigDriftPanel — drift report of one router (R9): counts, comparison,
 * baseline; "Jetzt vergleichen" (R10), "Als neuen Stand übernehmen" /
 * "Nur als gesehen merken" (R11) and "Unterschiede ansehen" (opens the diff
 * baseline → live). Loaded with the detail; no background polling.
 */

import React, { useState } from 'react';
import type { ConfigApi, DriftAckChoice, DriftState, DriftSummary } from './configTypes';
import {
  COMPARISON_LABEL,
  DRIFT_STATE_LABEL,
  driftText,
  formatTime,
  isDriftOpen,
  isOwnDrift,
  label,
  sanitizeNote,
} from './configLogic.ts';
import { Badge, ErrorBox, Spinner } from './configUi';

export function ConfigDriftPanel({ api, routerId, drift, summary, enabled, readOnly, onChanged, onShowDiff }: {
  api: ConfigApi;
  routerId: string;
  drift: DriftState | null;
  /** The same check in the router list: number, risk and origin of the changes. */
  summary: DriftSummary | null;
  enabled: boolean;
  readOnly: boolean;
  onChanged: (d: DriftState) => void;
  onShowDiff: (baselineBackupId: string) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [note, setNote] = useState('');
  const report = drift?.report ?? null;
  const open = isDriftOpen(drift);

  const run = async (what: string, fn: () => Promise<DriftState>) => {
    setBusy(what);
    setError(null);
    try {
      onChanged(await fn());
      setNote('');
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  const ack = (state: DriftAckChoice) => {
    if (!report?.driftId) return;
    const id = report.driftId;
    void run(state, () => api.driftAck(routerId, id, state, sanitizeNote(note) || undefined));
  };

  return (
    <div className="cfg-stack">
      <div className="diag-kv">
        <span>Zustand <Badge tone={!open ? 'muted' : report?.criticalCount ? 'critical' : isOwnDrift(summary) ? 'info' : 'warn'}>{label(DRIFT_STATE_LABEL, drift?.state ?? 'unknown')}</Badge></span>
        {report && (
          <>
            {open && summary && isDriftOpen(summary)
              ? <span className={report.criticalCount ? 'cfg-text-critical' : ''}>{driftText(summary)}</span>
              : <span className={report.criticalCount ? 'cfg-text-critical' : ''}><b>{report.criticalCount}</b> kritisch</span>}
            <span className={report.unknownCount ? 'cfg-text-warn' : ''}><b>{report.unknownCount}</b> nicht einstufbar</span>
            <span>Vergleich {label(COMPARISON_LABEL, report.comparison)}</span>
            <span>geprüft {formatTime(report.checkedAt)}</span>
          </>
        )}
      </div>
      {!report && <div className="cfg-empty">Dieser Router wurde noch nicht verglichen.</div>}
      {report && report.comparison !== 'complete' && (
        <div className="cfg-hint">Nicht alle Konfigurationen ließen sich vergleichen; das Ergebnis ist kein vollständiger Befund.</div>
      )}
      {open && isOwnDrift(summary) && (
        <div className="cfg-hint">Diese Änderungen kommen von dir oder einer Automatik über Home Assistant. Passt alles, übernimm sie als neuen Stand.</div>
      )}
      {open && (
        <div className="cfg-hint">
          Übernehmen heißt: So wie der Router jetzt eingestellt ist, ist es richtig. Auf dem Router ändert sich dabei nichts.
          Kennst du eine Änderung nicht, sieh dir zuerst die Unterschiede an.
        </div>
      )}
      {open && (
        <label className="diag-field diag-field--block">
          <span className="diag-field__label">Notiz zur Bestätigung (optional, höchstens 200 Zeichen)</span>
          <input value={note} maxLength={200} onChange={e => setNote(e.target.value)} spellCheck={false} />
        </label>
      )}
      <div className="diag-actions">
        <button type="button" className="diag-btn cfg-btn" disabled={busy !== null || readOnly || !enabled}
          onClick={() => void run('check', () => api.driftCheck(routerId))}>
          Jetzt vergleichen
        </button>
        {report?.baselineBackupId && (
          <button type="button" className="diag-btn cfg-btn" onClick={() => onShowDiff(report.baselineBackupId as string)}>
            Unterschiede ansehen
          </button>
        )}
        {open && report?.driftId && (
          <>
            <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={busy !== null || readOnly}
              onClick={() => ack('known')}>
              Als neuen Stand übernehmen
            </button>
            <button type="button" className="diag-btn cfg-btn" disabled={busy !== null || readOnly}
              title="Keine Meldung mehr zu dieser Änderung; verglichen wird weiter mit dem alten Stand"
              onClick={() => ack('acknowledged')}>
              Nur als gesehen merken
            </button>
          </>
        )}
      </div>
      {busy === 'check' && <Spinner text="Konfiguration wird vom Router gelesen und verglichen …" />}
      {busy === 'known' && <Spinner text="Der jetzige Stand wird gelesen und gespeichert …" />}
      <ErrorBox error={error} />
      {drift && drift.acks.length > 0 && (
        <ul className="cfg-list">
          {drift.acks.map((a, i) => (
            <li key={`${a.driftId}-${i}`}>
              {label(DRIFT_STATE_LABEL, a.state)} {formatTime(a.at)}{a.mine ? ' (von dir)' : ''}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
