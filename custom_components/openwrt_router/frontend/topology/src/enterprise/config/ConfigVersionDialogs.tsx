/**
 * ConfigVersionDialogs — describe a stored version (R21) and delete one
 * (R22, R15, R20). Deleting asks first: the dialog says what is lost, the
 * button works only after the tick, and closing the dialog withdraws the
 * request. Shared by "Experte" and "Einfach".
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import type { ConfigApi, DeletePlan, Version } from './configTypes';
import { REASON_LABEL, formatTime, label, sanitizeNote } from './configLogic.ts';
import { deleteWarnings } from './configArchive.ts';
import { ConfigModal } from './ConfigApprovalDialog';
import { ErrorBox, Notice, Skeleton, Spinner } from './configUi';

function VersionLine({ version, routerName }: { version: Version; routerName: string }) {
  return (
    <div className="diag-kv">
      <span>Router <b>{routerName}</b></span>
      <span>Sicherung vom <b>{formatTime(version.createdAt)}</b></span>
      <span>{label(REASON_LABEL, version.reason)}</span>
      {version.note && <span>„{version.note}“</span>}
    </div>
  );
}

export function ConfigNoteDialog({ api, version, routerName, onClose, onSaved }: {
  api: ConfigApi;
  version: Version;
  routerName: string;
  onClose: () => void;
  onSaved: (v: Version) => void;
}) {
  const [text, setText] = useState(version.note ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const clean = sanitizeNote(text);
  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.setNote(version.backupId, clean));
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };
  return (
    <ConfigModal title="Sicherung beschreiben" onClose={onClose}>
      <form className="cfg-stack" onSubmit={e => void save(e)}>
        <VersionLine version={version} routerName={routerName} />
        <label className="diag-field diag-field--block">
          <span className="diag-field__label">Beschreibung (höchstens 200 Zeichen, leer entfernt sie)</span>
          <input value={text} maxLength={200} autoFocus onChange={e => setText(e.target.value)} placeholder="z. B. vor dem Firmware-Update" />
        </label>
        <div className="cfg-hint">Bitte keine Passwörter eintragen: Die Beschreibung wird offen gespeichert.</div>
        <ErrorBox error={error} />
        <div className="diag-actions cfg-wizard__nav">
          {busy && <Spinner text="Wird gespeichert …" />}
          <button type="button" className="diag-btn cfg-btn" onClick={onClose}>Abbrechen</button>
          <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={busy || clean === (version.note ?? '')}>Speichern</button>
        </div>
      </form>
    </ConfigModal>
  );
}

export function ConfigDeleteDialog({ api, version, routerName, onClose, onDeleted }: {
  api: ConfigApi;
  version: Version;
  routerName: string;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [plan, setPlan] = useState<DeletePlan | null>(null);
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  /** The open request; withdrawn when the dialog goes without deleting. */
  const open = useRef<string | null>(null);
  const alive = useRef(true);

  const withdraw = useCallback(() => {
    const id = open.current;
    open.current = null;
    // Best effort: an unused request ends by itself after a few minutes.
    if (id) void api.reject(id).catch(() => undefined);
  }, [api]);

  const ask = useCallback(async () => {
    setError(null);
    setPlan(null);
    setSure(false);
    try {
      const p = await api.requestDelete(version.backupId);
      open.current = p.approval.approvalId;
      if (alive.current) setPlan(p);
      else withdraw();
    } catch (err) {
      if (alive.current) setError(err);
    }
  }, [api, version.backupId, withdraw]);

  useEffect(() => {
    alive.current = true;
    void ask();
    return () => { alive.current = false; withdraw(); };
  }, [ask, withdraw]);

  const remove = async () => {
    if (!plan || !sure || busy) return;
    const id = plan.approval.approvalId;
    setBusy(true);
    setError(null);
    // From here on the request is being used and must not be withdrawn.
    open.current = null;
    try {
      await api.approve(id, { acknowledgeDelete: true });
      await api.execute(id);
      onDeleted();
    } catch (err) {
      if (!alive.current) return;
      setError(err);
      setPlan(null);
      setBusy(false);
    }
  };

  const warnings = plan ? deleteWarnings(plan) : [];
  return (
    <ConfigModal title="Sicherung löschen?" onClose={onClose} sticky={busy}>
      <div className="cfg-stack">
        <VersionLine version={version} routerName={routerName} />
        <Notice tone="warn">Gelöscht wird nur diese Sicherung in Home Assistant. Am Router ändert sich nichts. Zurückholen lässt sie sich nicht.</Notice>
        {warnings.map(w => <Notice key={w.text} tone={w.serious ? 'error' : 'info'}>{w.text}</Notice>)}
        {plan === null && error === null && <Skeleton rows={2} />}
        <ErrorBox error={error} />
        {plan && (
          <label className="diag-check cfg-confirm">
            <input type="checkbox" checked={sure} disabled={busy} onChange={e => setSure(e.target.checked)} />
            Ja, ich will diese Sicherung endgültig löschen.
          </label>
        )}
        <div className="diag-actions cfg-wizard__nav">
          {busy && <Spinner text="Wird gelöscht …" />}
          {error !== null && <button type="button" className="diag-btn cfg-btn" onClick={() => void ask()}>Erneut versuchen</button>}
          <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={onClose}>Behalten</button>
          <button type="button" className="diag-btn cfg-btn cfg-btn--danger" disabled={!plan || !sure || busy} onClick={() => void remove()}>
            Endgültig löschen
          </button>
        </div>
      </div>
    </ConfigModal>
  );
}
