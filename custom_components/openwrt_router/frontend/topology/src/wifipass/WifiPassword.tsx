/**
 * WifiPassword — one new Wi-Fi password for all routers, and which devices are
 * still missing afterwards. Card in "Einfach", Enterprise tab in "Experte".
 * The typed password stays in this component's state (for the QR code) and is
 * gone when the page or the result is closed.
 */

import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { QrCode } from '../simple/GuestWifiCard';
import { countLabel } from '../utils/format';
import type { CurrentPassword, PasswordRun, PasswordState, Same, WifiNetwork, WifiPassApi } from './wifiPassApi';
import {
  PHASES, devicesHead, errorText, missing, passwordProblem, reasonText, routerState, runHead, sameText, skippable, suggestPassword, wifiQrText, type Tone,
} from './wifiPassModel';

const IDLE_MS = 60_000;
const BUSY_MS = 3_000;
const AFTER_MS = 10_000;
/** The shown password hides itself again. */
const SHOW_MS = 60_000;
const TYPING_MS = 500;
const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

function Head({ tone, text }: { tone: Tone; text: string }) {
  return (
    <div className={`wp-head simple-tone--${tone}`} role="status">
      <span className="simple-sign" aria-hidden="true">{SIGN[tone]}</span>
      <strong className="wp-head__title">{text}</strong>
    </div>
  );
}

export function JoinCode({ ssid, password }: { ssid: string; password: string }) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return <button type="button" className="simple-link wp-btn btn-go" onClick={() => setOpen(true)}>QR-Code für Handys zeigen</button>;
  }
  return (
    <div className="guest-access">
      <QrCode text={wifiQrText(ssid, password)} label={`QR-Code für das WLAN ${ssid}`} />
      <div className="guest-access__text">
        <p>Mit der Kamera des Handys scannen und „Verbinden“ antippen.</p>
        <p className="guest-access__password">{password}</p>
        <button type="button" className="simple-link" onClick={() => setOpen(false)}>Ausblenden</button>
      </div>
    </div>
  );
}

export function RunPanel({ run, password, offline, sending, onSkip, onDismiss }: {
  run: PasswordRun; password: string; offline: boolean; sending: boolean;
  onSkip: (entryIds: string[]) => void; onDismiss: () => void;
}) {
  const head = runHead(run);
  const running = run.state === 'running';
  const at = PHASES.findIndex(p => p.id === run.phase);
  const silent = skippable(run);
  const after = run.state === 'done' || run.state === 'mixed';
  const open = missing(run);
  return (
    <div className="wp-panel">
      <Head tone={head.tone} text={head.text} />
      {offline && (
        <p className="wp-note" role="status">
          Gerade keine Verbindung zu Home Assistant. Hängt dieses Gerät selbst an „{run.ssid}“, verbinde es mit dem neuen
          Passwort. Klappt das nach fünf Minuten nicht, gilt wieder das alte.
        </p>
      )}
      {run.reason && <p>{reasonText(run.reason)}</p>}
      {running && at >= 0 && (
        <ol className="wp-steps">
          {PHASES.map((p, i) => (
            <li key={p.id} className={i < at ? 'wp-steps--done' : i === at ? 'wp-steps--now' : undefined} aria-current={i === at ? 'step' : undefined}>{p.text}</li>
          ))}
        </ol>
      )}
      <ul className="wp-routers">
        {run.routers.map(r => {
          const s = routerState(r);
          return (
            <li key={r.entry_id} className={`simple-tone--${s.tone}`}>
              <strong>{r.title}</strong> <span>{s.text}</span>
            </li>
          );
        })}
      </ul>
      {silent.length > 0 && (
        <div className="wp-note">
          <p>
            Du kannst ohne {silent.length === 1 ? 'diesen Router' : 'diese Router'} weitermachen. {silent.length === 1 ? 'Er behält' : 'Sie behalten'} dann
            das alte Passwort, bis du es später noch einmal änderst. Tu das nicht, wenn {silent.length === 1 ? 'er' : 'einer davon'} nur
            per WLAN an den anderen hängt.
          </p>
          <button type="button" className="simple-link wp-btn btn-go" disabled={sending || password === ''} onClick={() => onSkip(silent.map(r => r.entry_id))}>
            Ohne {silent.map(r => r.title).join(', ')} ändern
          </button>
        </div>
      )}
      {after && (
        <div className="wp-devices">
          <h3>Geräte</h3>
          <p role="status">{devicesHead(run)}</p>
          {open.length > 0 && (
            <>
              <ul>
                {open.map(d => <li key={d.mac}><strong>{d.name ?? 'Gerät ohne Namen'}</strong> <span className="wp-mac">{d.mac}</span></li>)}
              </ul>
              <p className="simple-note">
                Gib auf diesen Geräten das neue Passwort ein. Die Liste wird von selbst kürzer, das dauert je Gerät ein bis
                zwei Minuten. Was beim Ändern gerade nicht verbunden war, steht hier nicht.
              </p>
            </>
          )}
        </div>
      )}
      {after && run.same_elsewhere.length > 0 && (
        <p className="wp-note">
          Das alte Passwort gilt noch für: {run.same_elsewhere.join(', ')}. Kennt es jemand, der es nicht kennen soll, ändere es auch dort.
        </p>
      )}
      <div className="wp-actions">
        {after && password !== '' && <JoinCode ssid={run.ssid} password={password} />}
        {!running && <button type="button" className="simple-link wp-btn" disabled={sending} onClick={onDismiss}>Schließen</button>}
      </div>
    </div>
  );
}

export function CurrentView({ current }: { current: CurrentPassword }) {
  const { passwords, silent } = current;
  return (
    <div className="wp-current" role="status">
      {passwords.length === 1
        ? <p>Jetziges Passwort: <code className="wp-new">{passwords[0].password}</code></p>
        : (
          <>
            <p>Die Router haben verschiedene Passwörter. Ein neues gilt danach auf allen.</p>
            <ul>
              {passwords.map(p => <li key={p.password}><code className="wp-new">{p.password}</code> <span>{p.routers.join(', ')}</span></li>)}
            </ul>
          </>
        )}
      {silent.length > 0 && <p className="simple-note">Nicht geantwortet: {silent.join(', ')}</p>}
    </div>
  );
}

/** Reads the present password on a tap and forgets it again. Keyed by network. */
function CurrentPasswordBox({ api, ssid }: { api: WifiPassApi; ssid: string }) {
  const [current, setCurrent] = useState<CurrentPassword | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    if (!current) return undefined;
    const timer = setTimeout(() => setCurrent(null), SHOW_MS);
    return () => clearTimeout(timer);
  }, [current]);
  const show = async () => {
    setLoading(true);
    setError(null);
    try {
      const next = await api.current(ssid);
      if (alive.current) setCurrent(next);
    } catch (err) {
      if (alive.current) setError(errorText(err));
    } finally {
      if (alive.current) setLoading(false);
    }
  };
  return (
    <div className="wp-now">
      <button type="button" className="simple-link wp-btn" disabled={loading} onClick={() => { if (current) setCurrent(null); else void show(); }}>
        {loading ? 'Router werden gefragt …' : current ? 'Jetziges Passwort verbergen' : 'Jetziges Passwort anzeigen'}
      </button>
      {current && <CurrentView current={current} />}
      {error && <div className="wp-problem" role="alert">{error}</div>}
    </div>
  );
}

/** Compares while typing; null = not known (yet), which never blocks. */
function useSame(api: WifiPassApi, ssid: string, password: string, on: boolean): Same | null {
  const [found, setFound] = useState<{ ssid: string; password: string; same: Same } | null>(null);
  useEffect(() => {
    setFound(null);
    if (!on) return undefined;
    let alive = true;
    const timer = setTimeout(() => {
      api.compare(ssid, password).then(({ same }) => { if (alive) setFound({ ssid, password, same }); }, () => {});
    }, TYPING_MS);
    return () => { alive = false; clearTimeout(timer); };
  }, [api, ssid, password, on]);
  return found && found.ssid === ssid && found.password === password ? found.same : null;
}

export function ConfirmPanel({ network, routers, password, same = null, disabled, onStart, onCancel }: {
  network: WifiNetwork; routers: number; password: string; same?: Same | null; disabled: boolean; onStart: () => void; onCancel: () => void;
}) {
  return (
    <div className="wp-panel" role="group" aria-label="Änderung bestätigen">
      <strong>Passwort von „{network.ssid}“ jetzt ändern?</strong>
      <p>Neues Passwort: <code className="wp-new">{password}</code></p>
      {sameText(same) && <p className="wp-problem" role="status">{sameText(same)}</p>}
      <ul className="wp-facts">
        <li>Schreib es dir auf oder scanne vorher den QR-Code. Alle Geräte an diesem WLAN brauchen es danach.</li>
        {network.devices === 1 && <li>Gerade ist 1 Gerät verbunden. Es verliert die Verbindung, bis du dort das neue Passwort eingibst.</li>}
        {network.devices > 1 && <li>Gerade sind {network.devices} Geräte verbunden. Sie verlieren die Verbindung, bis du dort das neue Passwort eingibst.</li>}
        <li>{routers === 1 ? 'Der Router wird' : `Alle ${routers} Router werden`} zuerst geprüft. Stimmt etwas nicht, ändert sich nichts.</li>
        <li>Klappt es danach nicht überall, kommt das alte Passwort nach etwa vier Minuten von selbst zurück.</li>
        <li>Andere WLANs und Funkverbindungen zwischen Routern behalten ihr Passwort.</li>
      </ul>
      <div className="wp-actions">
        <JoinCode ssid={network.ssid} password={password} />
        <button type="button" className="simple-link wp-btn btn-go" disabled={disabled || same === 'all'} onClick={onStart}>Jetzt ändern</button>
        <button type="button" className="simple-link wp-btn" onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

export function LockedNote() {
  return (
    <p className="wp-note" role="note">
      <strong>Noch gesperrt.</strong> Das Ändern ist eingebaut, aber noch nicht freigegeben.
    </p>
  );
}

export function WifiPassword({ api, state, offline, onState }: {
  api: WifiPassApi; state: PasswordState; offline: boolean; onState: (state: PasswordState) => void;
}) {
  const [ssid, setSsid] = useState(state.networks.length === 1 ? state.networks[0].ssid : '');
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [touched, setTouched] = useState(false);
  const [asking, setAsking] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const same = useSame(api, ssid, password, state.released && !state.run && ssid !== '' && passwordProblem(password) === null);

  const send = async (request: () => Promise<PasswordState>) => {
    setSending(true);
    setError(null);
    try {
      const next = await request();
      if (alive.current) { onState(next); setAsking(false); }
    } catch (err) {
      if (alive.current) setError(isUnconfirmed(err) ? UNCONFIRMED_TEXT : errorText(err));
    } finally {
      if (alive.current) setSending(false);
    }
  };

  const run = state.run;
  if (run) {
    return (
      <>
        {error && <div className="wp-note wp-note--bad" role="alert">{error}</div>}
        <RunPanel
          run={run} password={password} offline={offline} sending={sending}
          onSkip={ids => void send(() => api.change(run.ssid, password, ids))}
          onDismiss={() => void send(async () => { const next = await api.dismiss(); if (alive.current && (run.state === 'done' || run.state === 'mixed')) setPassword(''); return next; })}
        />
      </>
    );
  }
  const network = state.networks.find(n => n.ssid === ssid);
  const problem = passwordProblem(password);
  const locked = !state.released;
  return (
    <>
      <div className="wp-head simple-tone--ok">
        <p className="wp-head__title">Einmal eingeben, alle Router übernehmen es.</p>
      </div>
      {locked && <LockedNote />}
      {error && <div className="wp-note wp-note--bad" role="alert">{error}</div>}
      {asking && network ? (
        <ConfirmPanel
          network={network} routers={state.routers} password={password} same={same} disabled={locked || sending}
          onStart={() => void send(() => api.change(ssid, password))} onCancel={() => setAsking(false)}
        />
      ) : (
        <form className="wp-form" autoComplete="off" onSubmit={e => { e.preventDefault(); setTouched(true); if (network && !problem && same !== 'all') setAsking(true); }}>
          {state.networks.length > 1 && (
            <label>
              WLAN
              <select value={ssid} onChange={e => setSsid(e.target.value)}>
                <option value="">WLAN auswählen</option>
                {state.networks.map(n => (
                  <option key={n.ssid} value={n.ssid}>{n.ssid} ({n.active ? countLabel(n.devices, 'Gerät', 'Geräte') : 'ausgeschaltet'})</option>
                ))}
              </select>
            </label>
          )}
          {network && !locked && <CurrentPasswordBox key={network.ssid} api={api} ssid={network.ssid} />}
          <label>
            {state.networks.length === 1 ? `Neues Passwort für „${state.networks[0].ssid}“` : 'Neues Passwort'}
            <input
              type={visible ? 'text' : 'password'} value={password} autoComplete="new-password" autoCapitalize="none" spellCheck={false}
              aria-invalid={(touched && problem !== null) || same === 'all'} aria-describedby="wp-problem"
              onChange={e => setPassword(e.target.value)}
            />
          </label>
          <div className="wp-actions">
            <button type="button" className="simple-link wp-btn" onClick={() => setVisible(v => !v)}>{visible ? 'Passwort verbergen' : 'Passwort anzeigen'}</button>
            <button type="button" className="simple-link wp-btn" onClick={() => { setPassword(suggestPassword()); setVisible(true); }}>Sicheres Passwort vorschlagen</button>
          </div>
          <div id="wp-problem" className="wp-problem" role="status">{touched && !network ? 'Wähle zuerst das WLAN aus.' : ((touched || password.length >= 8) && problem) || sameText(same)}</div>
          <button type="submit" className="simple-link wp-btn btn-go" disabled={locked}>Weiter</button>
        </form>
      )}
    </>
  );
}

/** Loads the state; often while a change runs and while devices are missing. */
export function useWifiPassword(api: WifiPassApi, initial: PasswordState | null) {
  const [state, setState] = useState<PasswordState | null>(initial);
  const [offline, setOffline] = useState(false);
  // An answer that was asked for before a change must not undo it.
  const turn = useRef(0);
  const accept = useCallback((next: PasswordState) => { turn.current += 1; setState(next); setOffline(false); }, []);
  const run = state?.run ?? null;
  const pace = run?.state === 'running' ? BUSY_MS : run && missing(run).length > 0 ? AFTER_MS : IDLE_MS;
  const admin = api.isAdmin();
  useEffect(() => {
    if (!admin) return undefined;
    let alive = true;
    const load = () => {
      const mine = turn.current;
      api.load().then(
        next => { if (alive && mine === turn.current) { setState(next); setOffline(false); } },
        () => { if (alive) setOffline(true); },
      );
    };
    load();
    const timer = setInterval(load, pace);
    return () => { alive = false; clearInterval(timer); };
  }, [api, admin, pace]);
  return { state, offline, accept };
}

/** Card in "Einfach"; administrators only, and only with a network. */
export function WifiPasswordCard({ api, initial = null }: { api: WifiPassApi; initial?: PasswordState | null }) {
  const { state, offline, accept } = useWifiPassword(api, initial);
  if (!api.isAdmin() || !state || (state.networks.length === 0 && !state.run)) return null;
  return (
    <section className="simple-card wp">
      <h2>WLAN-Passwort ändern</h2>
      <WifiPassword api={api} state={state} offline={offline} onState={accept} />
    </section>
  );
}

/** Enterprise tab in "Experte". */
export function WifiPasswordTab({ api, initial = null }: { api: WifiPassApi; initial?: PasswordState | null }) {
  const { state, offline, accept } = useWifiPassword(api, initial);
  return (
    <section className="settings-card wp wp--expert">
      <h3 className="view-title">WLAN-Passwort ändern</h3>
      {!api.isAdmin()
        ? <div className="settings-info">Das WLAN-Passwort dürfen nur Administratoren ändern.</div>
        : state
          ? <WifiPassword api={api} state={state} offline={offline} onState={accept} />
          : <div className="settings-info" role="status">{offline ? 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.' : 'Wird geladen …'}</div>}
    </section>
  );
}
