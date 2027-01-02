/**
 * ConfigApprovalDialog — export of a stored version in explicit steps
 * (plan 7.6): request (R13) → tick "contains all secrets in plain text" →
 * approve (R15) → download (R17). The state machine lives in configLogic
 * (exportReduce); without the tick neither approve nor download is possible.
 * The expiry time of the approval is shown; an expired one is requested anew.
 * With the option "zweiter Admin" the requester waits (the dialog asks every
 * 10 s) and another admin approves; the download stays with the requester.
 */

import React, { useEffect, useReducer, useRef } from 'react';
import type { Approval, ConfigApi, ExportArtifact, Version } from './configTypes';
import {
  APPROVAL_STATUS_LABEL,
  REASON_LABEL,
  canApprove,
  canDownload,
  exportApproveOptions,
  exportInit,
  exportReduce,
  formatRelative,
  formatTime,
  isExpired,
  isForeignExport,
  label,
  refreshedApproval,
  shortHash,
  waitsForOtherAdmin,
} from './configLogic.ts';
import { ArchiveError } from './ConfigUnlock';
import { Notice, Spinner, useClock } from './configUi';
import { keepTabInside } from './modalFocus.ts';

const ARTIFACT_LABEL: Record<ExportArtifact, string> = {
  archive: 'Vollarchiv (sysupgrade-Format, .tar.gz)',
  uci: 'UCI-Snapshot (JSON)',
  inventory: 'Bestandsaufnahme (JSON, Pakete und Hardware)',
};

export const PLAINTEXT_WARNING =
  'Das Archiv enthält alle Passwörter und Schlüssel des Routers im Klartext – unter anderem /etc/shadow '
  + '(Passwort-Hashes), SSH-Host-Keys, WLAN-, VPN- und TLS-Schlüssel. Die Datei sicher aufbewahren und nicht weitergeben.';

export function ConfigExportFlow({ api, version, resume, readOnly, onFinished }: {
  api: ConfigApi;
  version: Version;
  resume?: Approval | null;
  readOnly?: boolean;
  onFinished?: () => void;
}) {
  const [state, dispatch] = useReducer(exportReduce, undefined, () =>
    resume ? exportReduce(exportInit(), { type: 'resume', approval: resume }) : exportInit());
  const kinds = version.artifacts.map(a => a.kind).filter((k): k is ExportArtifact => k in ARTIFACT_LABEL);
  const [artifact, setArtifact] = React.useState<ExportArtifact>(kinds.includes('archive') ? 'archive' : kinds[0] ?? 'uci');
  const now = useClock(15_000);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const run = async <T,>(fn: () => Promise<T>, done: (v: T) => void) => {
    try {
      const v = await fn();
      if (alive.current) done(v);
    } catch (error) {
      if (alive.current) dispatch({ type: 'failed', error });
    }
  };

  const request = () => {
    dispatch({ type: 'request' });
    void run(() => api.requestExport(version.backupId, artifact), approval => dispatch({ type: 'requested', approval }));
  };
  const approve = () => {
    const options = exportApproveOptions(state, Date.now());
    if (!state.approval || !options) return;
    const id = state.approval.approvalId;
    dispatch({ type: 'approve' });
    void run(() => api.approve(id, options), approval => dispatch({ type: 'approved', approval }));
  };
  const download = () => {
    if (!state.approval || !canDownload(state, Date.now())) return;
    const id = state.approval.approvalId;
    dispatch({ type: 'download' });
    void run(() => api.download(id), r => { dispatch({ type: 'downloaded', filename: r.filename }); onFinished?.(); });
  };
  const reject = () => {
    if (!state.approval) return;
    const id = state.approval.approvalId;
    void run(() => api.reject(id), () => dispatch({ type: 'reset' }));
  };

  const a = state.approval;
  const expired = isExpired(a, now);
  const waiting = state.step === 'requested' && !expired && waitsForOtherAdmin(a);
  const foreign = isForeignExport(a);
  const waitingFor = waiting ? a : null;
  useEffect(() => {
    if (!waitingFor?.routerId) return undefined;
    const rid = waitingFor.routerId;
    const id = setInterval(() => {
      // A failed look is no news: the next one comes in 10 s, and the request ends by its own time.
      api.approvals(rid).then(
        list => { if (alive.current) dispatch({ type: 'refreshed', approval: refreshedApproval(waitingFor, list) }); },
        () => undefined,
      );
    }, 10_000);
    return () => clearInterval(id);
  }, [api, waitingFor]);

  return (
    <div className="cfg-stack">
      <div className="diag-kv">
        <span>Version <b>{formatTime(version.createdAt)}</b></span>
        <span>{label(REASON_LABEL, version.reason)}</span>
        <span className="diag-mono">{shortHash(version.sha256)}</span>
      </div>
      <Notice tone="error"><strong>Achtung: Klartext.</strong> {PLAINTEXT_WARNING}</Notice>

      {(state.step === 'idle' || (state.step === 'failed' && state.renew)) && (
        <>
          {kinds.length > 1 && (
            <fieldset className="diag-fieldset">
              <legend>Inhalt</legend>
              {kinds.map(k => (
                <label key={k} className="diag-check cfg-radio">
                  <input type="radio" name="cfg-artifact" checked={artifact === k} onChange={() => setArtifact(k)} />
                  {ARTIFACT_LABEL[k]}
                </label>
              ))}
            </fieldset>
          )}
          <div className="cfg-steps-note">Schritt 1 von 3: Export beantragen. Danach folgen Bestätigung und Download.</div>
          <div className="diag-actions">
            <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={readOnly} onClick={request}>
              {state.renew ? 'Neu beantragen' : 'Export beantragen'}
            </button>
          </div>
        </>
      )}

      {state.step === 'requesting' && <Spinner text="Antrag wird angelegt …" />}
      {state.step === 'approving' && <Spinner text="Wird freigegeben …" />}
      {state.step === 'downloading' && <Spinner text="Datei wird geladen …" />}

      {a && (state.step === 'requested' || state.step === 'approved') && (
        <>
          <div className="diag-kv">
            <span>Antrag <span className="diag-mono">{shortHash(a.approvalId)}</span></span>
            <span>{label(APPROVAL_STATUS_LABEL, a.status)}</span>
            <span className={expired ? 'cfg-text-critical' : ''}>
              {expired ? 'abgelaufen' : `gültig bis ${formatTime(a.expiresAt)} (${formatRelative(a.expiresAt, now)})`}
            </span>
          </div>
          {waiting && (
            <Notice tone="info">
              <strong>Ein anderer Administrator muss zustimmen.</strong> Er findet den Antrag im Panel bei diesem Router unter
              „Offene Freigaben“. Dieses Fenster fragt alle 10 Sekunden nach. Danach lädst du die Datei hier herunter.
            </Notice>
          )}
          {foreign && state.step === 'requested' && (
            <Notice tone="warn">
              <strong>Ein anderer Administrator möchte diese Version herunterladen.</strong> Nur freigeben, wenn du davon weißt.
            </Notice>
          )}
          {foreign && state.step === 'approved' && (
            <Notice tone="ok">Freigegeben. Herunterladen kann die Datei nur, wer den Antrag gestellt hat.</Notice>
          )}
          {!waiting && !(foreign && state.step === 'approved') && (
            <>
              <div className="cfg-steps-note">
                {state.step === 'requested' ? 'Schritt 2 von 3: bestätigen und freigeben.' : 'Schritt 3 von 3: herunterladen.'}
              </div>
              <label className="diag-check cfg-confirm">
                <input type="checkbox" checked={state.acknowledged}
                  onChange={e => dispatch({ type: 'acknowledge', value: e.target.checked })} />
                Ich habe verstanden, dass das Archiv Passwörter, Passwort-Hashes und private Schlüssel im Klartext enthält.
              </label>
            </>
          )}
          <div className="diag-actions">
            {state.step === 'requested' && !waiting && (
              <button type="button" className="diag-btn diag-btn--primary cfg-btn"
                disabled={readOnly || !canApprove(state, now)} onClick={approve}>
                Freigeben
              </button>
            )}
            {state.step === 'approved' && !foreign && (
              <button type="button" className="diag-btn diag-btn--primary cfg-btn"
                disabled={!canDownload(state, now)} onClick={download}>
                Herunterladen
              </button>
            )}
            {/* The core rejects pending requests only; an approved one simply runs out. */}
            {state.step === 'requested' && (
              <button type="button" className="diag-btn cfg-btn" onClick={reject}>
                {foreign ? 'Ablehnen' : 'Antrag verwerfen'}
              </button>
            )}
            {expired && !foreign && (
              <button type="button" className="diag-btn cfg-btn" onClick={() => { dispatch({ type: 'reset' }); }}>
                Neu beantragen
              </button>
            )}
          </div>
        </>
      )}

      {state.step === 'done' && (
        <Notice tone="ok">
          Download gestartet: <span className="diag-mono">{state.filename}</span>. Die Freigabe ist damit eingelöst.
        </Notice>
      )}

      {state.step === 'failed' && (
        <>
          {a?.status === 'rejected' && <Notice tone="warn">Der Antrag wurde abgelehnt.</Notice>}
          <ArchiveError api={api} error={state.error} onUnlocked={() => dispatch({ type: 'reset' })} />
          {!state.renew && (
            <div className="diag-actions">
              <button type="button" className="diag-btn cfg-btn" onClick={() => dispatch({ type: 'reset' })}>Von vorn</button>
            </div>
          )}
        </>
      )}
      {state.step === 'approved' && state.error !== null && <ArchiveError api={api} error={state.error} onUnlocked={download} />}
    </div>
  );
}

/** Modal wrapper around ConfigExportFlow. */
export function ConfigApprovalDialog(props: {
  api: ConfigApi;
  version: Version;
  resume?: Approval | null;
  readOnly?: boolean;
  onClose: () => void;
}) {
  return (
    <ConfigModal title="Version exportieren" onClose={props.onClose}>
      <ConfigExportFlow api={props.api} version={props.version} resume={props.resume} readOnly={props.readOnly} />
    </ConfigModal>
  );
}

/** The element with the keyboard focus, also inside the panel's shadow root. */
function focusedElement(): HTMLElement | null {
  if (typeof document === 'undefined') return null; // rendered to a string
  let at: Element | null = document.activeElement;
  while (at?.shadowRoot?.activeElement) at = at.shadowRoot.activeElement;
  return at instanceof HTMLElement ? at : null;
}

/** What a key press of React and one of the document have in common. */
type KeyEvent = Pick<KeyboardEvent, 'key' | 'shiftKey' | 'ctrlKey' | 'altKey' | 'metaKey' | 'defaultPrevented' | 'preventDefault'>;

export function ConfigModal({ title, onClose, children, sticky = false, escape = !sticky }: {
  title: string;
  onClose: () => void;
  /** Only the button closes it: a stray click must not lose what is typed or shown. */
  sticky?: boolean;
  /** Escape closes it. A sticky dialog says so itself, as long as nothing typed or shown would get lost. */
  escape?: boolean;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  // The button that opened it, taken while rendering: a field inside may take the focus before any effect runs.
  const opener = useRef<HTMLElement | null | undefined>(undefined);
  if (opener.current === undefined) opener.current = focusedElement();
  const leaving = useRef<ReturnType<typeof setTimeout>>();
  useEffect(() => {
    clearTimeout(leaving.current); // mounted again at once (React's strict mode): it did not close
    ref.current?.focus();
    // when it closes, the focus goes back to that button (a moment later: the page behind may render once more)
    return () => {
      const back = opener.current;
      leaving.current = setTimeout(() => { if (back?.isConnected) back.focus(); }, 0);
    };
  }, []);
  // A step took the button with the focus away, or locked it: the focus goes to
  // the dialog. Else Escape and the Tab key would work on the page behind it.
  useEffect(() => {
    const box = ref.current;
    if (!box || typeof MutationObserver === 'undefined') return undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const look = () => {
      clearTimeout(timer);
      // the browser drops the focus of a locked button with the next picture
      timer = setTimeout(() => {
        const at = focusedElement();
        if (!at || at === document.body) box.focus();
      }, 50);
    };
    const watch = new MutationObserver(look);
    watch.observe(box, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'] });
    return () => { watch.disconnect(); clearTimeout(timer); };
  }, []);
  const onKey = (e: KeyEvent) => {
    const box = ref.current;
    if (!box || e.defaultPrevented) return;
    if (e.key === 'Escape') {
      if (escape) onClose();
    } else if (e.key === 'Tab' && !e.ctrlKey && !e.altKey && !e.metaKey && keepTabInside(box, focusedElement(), e.shiftKey)) {
      e.preventDefault();
    }
  };
  // A click beside a dialog that stays open puts the focus on the page itself,
  // where the dialog hears no key. Such keys go by the same rule.
  const keyNow = useRef(onKey);
  keyNow.current = onKey;
  useEffect(() => {
    const lost = (e: KeyboardEvent) => {
      const at = focusedElement();
      if ((at && at !== document.body) || (ref.current && e.composedPath().includes(ref.current))) return;
      const root = ref.current?.getRootNode() as ParentNode | undefined;
      if (root?.querySelector('dialog[open]')) return; // the explanation of a term lies on top
      keyNow.current(e);
    };
    document.addEventListener('keydown', lost);
    return () => document.removeEventListener('keydown', lost);
  }, []);
  return (
    <div className="cfg-modal" role="presentation" onMouseDown={e => { if (!sticky && e.target === e.currentTarget) onClose(); }}>
      <div className="cfg-modal__box" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}
        onKeyDown={onKey}>
        <div className="cfg-modal__head">
          <span className="view-title">{title}</span>
          <button type="button" className="diag-btn cfg-btn" onClick={onClose} aria-label="Schließen">Schließen</button>
        </div>
        <div className="cfg-modal__body">{children}</div>
      </div>
    </div>
  );
}
