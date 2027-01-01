/**
 * ConfigEncryption — archive encryption (R24, R25) for "Experte" and
 * "Einfach": switch on in clear steps, unlock, bring older archives along,
 * switch off. Older archives stay as they are until the admin converts
 * them. Passphrase and code live in this component's memory only.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useReadOrder } from '../../brand/useLatestRead';
import type { ConfigApi, ConvertResult, EncryptionStatus } from './configTypes';
import { errorInfo, formatTime } from './configLogic.ts';
import { convertAgain, encryptionMode, encryptionSummary, passphraseProblem } from './configArchive.ts';
import { ConfigModal } from './ConfigApprovalDialog';
import { ArchiveError, PlainHttpNotice, SecretField, UnlockForm } from './ConfigUnlock';
import { Badge, ErrorBox, Notice, Skeleton, Spinner } from './configUi';

type Mode = ReturnType<typeof encryptionMode>;

const MODE_BADGE: Record<Mode, [string, string]> = {
  damaged: ['critical', 'Gestört'],
  off: ['muted', 'Aus'],
  off_sealed: ['warn', 'Aus, alte Archive verschlüsselt'],
  locked: ['ok', 'Ein, gesperrt'],
  open: ['info', 'Ein, entsperrt'],
};

/** Converts batch by batch until nothing is left or nothing moves any more. */
function Convert({ api, status, onStatus, readOnly, auto = false }: {
  api: ConfigApi;
  status: EncryptionStatus;
  onStatus: (s: EncryptionStatus) => void;
  readOnly?: boolean;
  auto?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [last, setLast] = useState<ConvertResult | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const run = async () => {
    setBusy(true);
    setError(null);
    setLast(null);
    try {
      let r: ConvertResult;
      do {
        r = await api.encryptionConvert();
        if (!alive.current) return;
        onStatus(r.status);
        setLast(r);
      } while (convertAgain(r));
    } catch (e) {
      if (alive.current) setError(e);
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  // After a new passphrase the older archives follow without another click.
  const started = useRef(false);
  useEffect(() => {
    if (!auto || started.current) return;
    started.current = true;
    void run();
  });

  const seal = status.active;
  const stuck = last !== null && !busy && last.remaining > 0;
  if (status.toConvert === 0 && last === null) return null;
  return (
    <div className="cfg-stack">
      {status.toConvert > 0 && (
        <>
          <div className="cfg-hint">
            {seal
              ? 'Ältere Archive sind noch nicht so gespeichert wie neue. Jedes alte Archiv wird erst entfernt, wenn das neue gelesen und geöffnet werden konnte.'
              : 'Die Verschlüsselung ist aus, ältere Archive sind aber noch verschlüsselt. Du kannst sie wieder im Klartext speichern.'}
          </div>
          <div className="diag-actions">
            <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={busy || readOnly} onClick={() => void run()}>
              {seal ? `Ältere Archive verschlüsseln (${status.toConvert})` : `Ältere Archive entschlüsseln (${status.toConvert})`}
            </button>
            {busy && <Spinner text={`Noch ${status.toConvert} …`} />}
          </div>
        </>
      )}
      <ArchiveError api={api} error={error} onUnlocked={s => { onStatus(s); void run(); }} />
      {last !== null && last.remaining === 0 && !busy && (
        <Notice tone="ok">{seal ? 'Fertig. Alle Archive sind verschlüsselt.' : 'Fertig. Alle Archive sind wieder im Klartext gespeichert.'}</Notice>
      )}
      {stuck && (
        <Notice tone="warn">
          {last.remaining === 1 ? '1 Archiv blieb unverändert' : `${last.remaining} Archive blieben unverändert`}. Es ist nichts
          verloren gegangen. Vielleicht gehört {last.remaining === 1 ? 'es' : 'dazu'} eine frühere Passphrase: damit entsperren und erneut versuchen.
        </Notice>
      )}
    </div>
  );
}

type SetupStep = 'choose' | 'code' | 'repeat' | 'done';
const SETUP_STEPS: ReadonlyArray<readonly [SetupStep, string]> = [
  ['choose', 'Passphrase'], ['code', 'Notfall-Code'], ['repeat', 'Bestätigen'], ['done', 'Fertig'],
];

/** First setup, or (`change`) a new passphrase while the old one is open. */
function SetupDialog({ api, status, change, onStatus, onClose }: {
  api: ConfigApi;
  status: EncryptionStatus;
  change: boolean;
  onStatus: (s: EncryptionStatus) => void;
  onClose: () => void;
}) {
  const [step, setStep] = useState<SetupStep>('choose');
  const [pass, setPass] = useState('');
  const [code, setCode] = useState('');
  const [written, setWritten] = useState(false);
  const [again, setAgain] = useState('');
  const [codeAgain, setCodeAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const problem = passphraseProblem(pass);
  const at = SETUP_STEPS.findIndex(([id]) => id === step);
  // Escape closes while nothing would get lost: before the first letter, and at the end
  const untouched = !busy && (step === 'done' || (step === 'choose' && pass === ''));

  const send = async (fn: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const prepare = (e: React.FormEvent) => {
    e.preventDefault();
    if (problem !== null) return;
    void send(async () => {
      const r = await api.encryptionPrepare(pass);
      onStatus(r.status);
      setCode(r.recoveryCode);
      setPass(''); // typed again in step 3, so a typing mistake shows
      setWritten(false);
      setStep('code');
    });
  };
  const confirm = (e: React.FormEvent) => {
    e.preventDefault();
    void send(async () => {
      onStatus(await api.encryptionConfirm(again, codeAgain));
      setCode('');
      setAgain('');
      setCodeAgain('');
      setStep('done');
    });
  };
  const restart = () => {
    setError(null);
    setCode('');
    setAgain('');
    setCodeAgain('');
    setStep('choose');
  };

  return (
    <ConfigModal title={change ? 'Passphrase ändern' : 'Archive verschlüsseln'} onClose={onClose} sticky escape={untouched}>
      <div className="cfg-stack">
        <ol className="cfg-stepper" aria-label="Schritte">
          {SETUP_STEPS.map(([id, title], i) => (
            <li key={id} className={`cfg-stepper__item${i === at ? ' active' : ''}${i < at ? ' done' : ''}`} aria-current={i === at ? 'step' : undefined}>
              <span className="cfg-stepper__num">{i + 1}</span>
              <span className="cfg-stepper__label">{title}</span>
            </li>
          ))}
        </ol>

        {step === 'choose' && (
          <form className="cfg-stack" onSubmit={prepare}>
            <div className="cfg-text">
              {change
                ? 'Du bekommst eine neue Passphrase und einen neuen Notfall-Code. Bis zum letzten Schritt gelten die alten weiter.'
                : 'Ein Archiv enthält alle Passwörter und Schlüssel eines Routers. Verschlüsselt kann es nur öffnen, wer die Passphrase oder den Notfall-Code hat. Gesichert wird weiter von selbst, dafür braucht es keine Eingabe.'}
            </div>
            <Notice tone="error">
              <strong>Wichtig:</strong> Sind Passphrase und Notfall-Code beide verloren, kann niemand die verschlüsselten Archive
              wieder öffnen.
            </Notice>
            <PlainHttpNotice />
            <SecretField label="Neue Passphrase, zum Beispiel vier zufällige Wörter" value={pass} onChange={setPass} newSecret autoFocus
              hint={pass === '' ? 'Mindestens 12 Zeichen.' : problem ?? 'Gut.'} />
            <ErrorBox error={error} />
            <div className="diag-actions cfg-wizard__nav">
              {busy && <Spinner text="Schlüssel wird erzeugt …" />}
              <button type="button" className="diag-btn cfg-btn" onClick={onClose}>Abbrechen</button>
              <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={busy || problem !== null}>Weiter</button>
            </div>
          </form>
        )}

        {step === 'code' && (
          <>
            <div className="cfg-text">
              Das ist dein Notfall-Code. Er öffnet die Archive, wenn du die Passphrase vergisst. Schreibe ihn jetzt auf und
              bewahre ihn getrennt von Home Assistant auf. Er wird nur dieses eine Mal angezeigt.
            </div>
            <div className="cfg-code cfg-recovery" aria-label="Notfall-Code">{code}</div>
            <label className="diag-check cfg-confirm">
              <input type="checkbox" checked={written} onChange={e => setWritten(e.target.checked)} />
              Ich habe den Notfall-Code aufgeschrieben.
            </label>
            <div className="diag-actions cfg-wizard__nav">
              <button type="button" className="diag-btn cfg-btn" onClick={onClose}>Abbrechen</button>
              <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={!written} onClick={() => setStep('repeat')}>Weiter</button>
            </div>
          </>
        )}

        {step === 'repeat' && (
          <form className="cfg-stack" onSubmit={confirm}>
            <div className="cfg-text">
              Gib beides noch einmal ein. So ist sicher, dass Passphrase und Zettel stimmen. {change ? 'Erst danach gilt die neue Passphrase.' : 'Erst danach wird verschlüsselt.'}
            </div>
            <SecretField label="Passphrase" value={again} onChange={setAgain} newSecret autoFocus />
            <label className="diag-field diag-field--block">
              <span className="diag-field__label">Notfall-Code vom Zettel</span>
              <input className="cfg-code-input" value={codeAgain} maxLength={80} autoComplete="off" autoCapitalize="characters" spellCheck={false}
                onChange={e => setCodeAgain(e.target.value)} />
            </label>
            <ErrorBox error={error} />
            <div className="diag-actions cfg-wizard__nav">
              {busy && <Spinner text="Wird geprüft …" />}
              <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={restart}>Von vorn</button>
              <button type="button" className="diag-btn cfg-btn" disabled={busy} onClick={() => { setError(null); setStep('code'); }}>Code noch einmal zeigen</button>
              <button type="submit" className="diag-btn diag-btn--primary cfg-btn" disabled={busy || again === '' || codeAgain.trim() === ''}>{change ? 'Neue Passphrase übernehmen' : 'Verschlüsselung einschalten'}</button>
            </div>
          </form>
        )}

        {step === 'done' && (
          <>
            {change ? (
              <Notice tone="ok">
                <strong>Die neue Passphrase gilt.</strong> Die älteren Archive werden jetzt darauf umgestellt. Alte Passphrase und
                alten Notfall-Code erst wegwerfen, wenn hier „Fertig“ steht.
              </Notice>
            ) : (
              <Notice tone="ok"><strong>Die Verschlüsselung ist eingeschaltet.</strong> Neue Archive werden ab jetzt verschlüsselt gespeichert.</Notice>
            )}
            <Convert api={api} status={status} onStatus={onStatus} auto={change} />
            <div className="diag-actions cfg-wizard__nav">
              <button type="button" className="diag-btn cfg-btn" onClick={onClose}>Schließen</button>
            </div>
          </>
        )}
      </div>
    </ConfigModal>
  );
}

function DisableDialog({ api, onStatus, onClose }: { api: ConfigApi; onStatus: (s: EncryptionStatus) => void; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const off = async () => {
    setBusy(true);
    setError(null);
    try {
      onStatus(await api.encryptionDisable());
      onClose();
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  };
  return (
    <ConfigModal title="Verschlüsselung ausschalten?" onClose={onClose}>
      <div className="cfg-stack">
        <Notice tone="warn">Neue Archive werden dann wieder im Klartext gespeichert, mit allen Passwörtern des Routers.</Notice>
        <div className="cfg-text">
          Schon verschlüsselte Archive bleiben verschlüsselt. Passphrase und Notfall-Code also weiter aufbewahren.
        </div>
        <ErrorBox error={error} />
        <div className="diag-actions cfg-wizard__nav">
          <button type="button" className="diag-btn cfg-btn" onClick={onClose}>Eingeschaltet lassen</button>
          <button type="button" className="diag-btn cfg-btn cfg-btn--danger" disabled={busy} onClick={() => void off()}>Ausschalten</button>
        </div>
      </div>
    </ConfigModal>
  );
}

export function ConfigEncryption({ api, readOnly = false }: { api: ConfigApi; readOnly?: boolean }) {
  const [status, setStatus] = useState<EncryptionStatus | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [dialog, setDialog] = useState<'setup' | 'change' | 'disable' | null>(null);
  const [unlocking, setUnlocking] = useState<'open' | 'change' | null>(null);

  // an answer asked before a change must not undo it
  const order = useReadOrder();
  const accept = useCallback((s: EncryptionStatus) => { order.written(); setStatus(s); }, [order]);
  const load = useCallback(async () => {
    const turn = order.ask();
    try {
      const next = await api.encryption();
      if (!turn.take()) return;
      setStatus(next);
      setError(null);
    } catch (e) {
      if (!turn.overtaken()) setError(e);
    }
  }, [api, order]);
  useEffect(() => { void load(); }, [load]);

  // The keys close by themselves: show it when that moment has passed.
  const until = status?.unlockedUntil ?? null;
  useEffect(() => {
    if (until === null) return undefined;
    const ms = Date.parse(until) - Date.now();
    if (!Number.isFinite(ms)) return undefined;
    const t = window.setTimeout(() => void load(), Math.min(Math.max(ms, 0) + 1_500, 3_600_000));
    return () => window.clearTimeout(t);
  }, [until, load]);

  if (status === null) {
    // An older backend has no such route.
    if (error !== null && errorInfo(error).kind === 'other') return <div className="cfg-hint">Nicht verfügbar.</div>;
    return error !== null ? <ErrorBox error={error} onRetry={() => void load()} /> : <Skeleton rows={2} />;
  }

  const mode = encryptionMode(status);
  const [tone, text] = MODE_BADGE[mode];
  const sealed = status.archivesEncrypted > 0;
  const lock = async () => {
    setActionError(null);
    try {
      accept(await api.encryptionLock());
    } catch (e) {
      setActionError(e);
    }
  };

  return (
    <div className="cfg-stack">
      <div className="cfg-approval">
        <Badge tone={tone}>{text}</Badge>
        <span className="cfg-text">{encryptionSummary(status)}</span>
      </div>
      {mode === 'damaged' && (
        <Notice tone="error">
          <strong>Die gespeicherten Schlüsseldaten sind beschädigt.</strong> Damit nichts ungewollt im Klartext landet, werden gerade
          keine neuen Archive gespeichert. Vorhandene Archive lassen sich mit Passphrase oder Notfall-Code weiter öffnen.
          Zum Weitermachen ausschalten und danach neu einrichten.
        </Notice>
      )}
      {(mode === 'off' || mode === 'off_sealed') && (
        <div className="cfg-hint">Ohne Verschlüsselung kann jeder, der an die Dateien von Home Assistant kommt, die Passwörter der Router lesen.</div>
      )}
      {mode === 'open' && (
        <div className="cfg-hint">Entsperrt bis {formatTime(until)}. Danach sperrt es sich von selbst.</div>
      )}
      {mode === 'locked' && (
        <div className="cfg-hint">Neue Archive werden verschlüsselt gespeichert. Nur zum Prüfen, Exportieren und Wiederherstellen braucht es die Passphrase.</div>
      )}

      <div className="diag-actions">
        {(mode === 'off' || mode === 'off_sealed') && (
          <button type="button" className="diag-btn diag-btn--primary cfg-btn" disabled={readOnly} onClick={() => setDialog('setup')}>Verschlüsselung einrichten …</button>
        )}
        {!status.unlocked && (sealed || status.active) && (
          <button type="button" className="diag-btn cfg-btn" aria-expanded={unlocking === 'open'} onClick={() => setUnlocking(u => (u === 'open' ? null : 'open'))}>Entsperren</button>
        )}
        {status.unlocked && <button type="button" className="diag-btn cfg-btn" onClick={() => void lock()}>Jetzt sperren</button>}
        {status.active && !status.damaged && (
          <button type="button" className="diag-btn cfg-btn" disabled={readOnly} onClick={() => { if (mode === 'open') setDialog('change'); else setUnlocking('change'); }}>Passphrase ändern …</button>
        )}
        {(status.active || status.damaged) && (
          <button type="button" className="diag-btn cfg-btn" disabled={readOnly} onClick={() => setDialog('disable')}>Ausschalten …</button>
        )}
      </div>
      <ErrorBox error={actionError} />
      {unlocking !== null && !status.unlocked && (
        <>
          {unlocking === 'change' && <div className="cfg-hint">Zum Ändern zuerst mit der bisherigen Passphrase oder dem Notfall-Code entsperren.</div>}
          <UnlockForm api={api} onUnlocked={s => { accept(s); if (unlocking === 'change') setDialog('change'); setUnlocking(null); }} />
        </>
      )}
      {mode !== 'damaged' && dialog !== 'setup' && dialog !== 'change' && <Convert api={api} status={status} onStatus={accept} readOnly={readOnly} />}

      {(sealed || status.active) && (
        <details className="cfg-group">
          <summary className="cfg-group__head"><span className="cfg-group__title">Passphrase vergessen oder ändern</span></summary>
          <ul className="cfg-list cfg-forgot">
            <li>Vergessen: Der Notfall-Code öffnet die Archive genauso. Bei „Passphrase ändern“ eingeben und eine neue Passphrase wählen.</li>
            <li>Ändern: „Passphrase ändern“ drücken. Die älteren Archive werden danach von selbst umgestellt. Schon kopierte Dateien öffnen weiter mit der alten Passphrase.</li>
            <li>Beides verloren: Die verschlüsselten Archive bleiben zu. Dann ausschalten, neu einrichten und die Router neu sichern.</li>
          </ul>
        </details>
      )}

      {(dialog === 'setup' || dialog === 'change') && <SetupDialog api={api} status={status} change={dialog === 'change'} onStatus={accept} onClose={() => { setDialog(null); void load(); }} />}
      {dialog === 'disable' && <DisableDialog api={api} onStatus={accept} onClose={() => setDialog(null)} />}
    </div>
  );
}
