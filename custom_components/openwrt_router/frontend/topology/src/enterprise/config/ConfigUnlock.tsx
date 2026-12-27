/**
 * ConfigUnlock — passphrase field and "unlock" for encrypted archives, and
 * the error box that offers it right where an archive was needed. What is
 * typed stays in the component and is dropped after the request.
 */

import React, { useId, useState } from 'react';
import type { ConfigApi, EncryptionStatus } from './configTypes';
import { isArchiveLocked } from './configArchive.ts';
import { ErrorBox, Notice, Spinner } from './configUi';

export function SecretField({ label, value, onChange, hint, newSecret = false, autoFocus = false }: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  hint?: string | null;
  /** A passphrase being chosen (password managers offer to save it). */
  newSecret?: boolean;
  autoFocus?: boolean;
}) {
  const [shown, setShown] = useState(false);
  const id = useId();
  return (
    <div className="diag-field diag-field--block">
      <label className="diag-field__label" htmlFor={id}>{label}</label>
      <span className="cfg-secret">
        <input id={id} type={shown ? 'text' : 'password'} value={value} maxLength={400} autoFocus={autoFocus}
          autoComplete={newSecret ? 'new-password' : 'current-password'} autoCapitalize="none" spellCheck={false}
          aria-describedby={hint ? `${id}-hint` : undefined} onChange={e => onChange(e.target.value)} />
        <button type="button" className="diag-btn cfg-btn" aria-pressed={shown} onClick={() => setShown(s => !s)}>
          {shown ? 'Verbergen' : 'Anzeigen'}
        </button>
      </span>
      {hint && <span id={`${id}-hint`} className="cfg-hint">{hint}</span>}
    </div>
  );
}

/** Without HTTPS the passphrase crosses the network readable. */
export function PlainHttpNotice() {
  if (typeof window === 'undefined' || window.location.protocol !== 'http:') return null;
  return (
    <Notice tone="warn">
      Diese Seite ist ohne HTTPS geöffnet. Die Passphrase geht dann unverschlüsselt durch dein Netzwerk.
    </Notice>
  );
}

export function UnlockForm({ api, onUnlocked }: { api: ConfigApi; onUnlocked: (s: EncryptionStatus) => void }) {
  const [secret, setSecret] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy || secret === '') return;
    setBusy(true);
    setError(null);
    try {
      const status = await api.encryptionUnlock(secret);
      setSecret('');
      setBusy(false);
      onUnlocked(status);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };
  return (
    <form className="cfg-stack" onSubmit={e => void submit(e)}>
      <PlainHttpNotice />
      <SecretField label="Passphrase oder Notfall-Code" value={secret} onChange={setSecret} />
      <div className="diag-actions">
        <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={busy || secret === ''}>Entsperren</button>
        {busy && <Spinner text="Wird geprüft …" />}
      </div>
      <ErrorBox error={error} />
    </form>
  );
}

/** ErrorBox that asks for the passphrase when the archive is locked. */
export function ArchiveError({ api, error, onRetry, onUnlocked }: {
  api: ConfigApi;
  error: unknown;
  onRetry?: () => void;
  onUnlocked: (s: EncryptionStatus) => void;
}) {
  if (!isArchiveLocked(error)) return <ErrorBox error={error} onRetry={onRetry} />;
  return (
    <div className="cfg-stack cfg-locked">
      <Notice tone="info">
        <strong>Das Archiv ist verschlüsselt.</strong> Entsperren gilt für alle Archive und endet nach 15 Minuten von selbst.
      </Notice>
      <UnlockForm api={api} onUnlocked={onUnlocked} />
    </div>
  );
}
