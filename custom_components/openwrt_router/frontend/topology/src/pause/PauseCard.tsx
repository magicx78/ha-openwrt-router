/**
 * PauseCard — switch the internet of chosen devices off and on. Shown in both
 * views; choosing devices and the setup on the router are for administrators.
 * A state is what the router confirmed, never what was just tapped.
 */

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import { useFreshLoad } from '../brand/useLatestRead';
import { StatePill } from '../brand/Controls';
import {
  pauseErrorCode, pauseErrorText,
  type PauseApi, type PauseChoice, type PauseGateway, type PauseOverview, type PauseState, type SetupQuestion,
} from './pauseApi';

export const STATE_TEXT: Record<PauseState, string> = {
  online: 'Internet an',
  paused: 'Internet pausiert',
  unknown: 'Zustand unbekannt',
};

const LIMITS = 'Die Pause gilt nur für das Internet. Drucker, Musik und Filme im Heimnetz gehen weiter, und ein Handy kann über seinen Mobilfunk ins Internet.';

export function DeviceRows({ gateway, busy, onSet }: {
  gateway: PauseGateway;
  busy: boolean;
  onSet: (device: string, paused: boolean) => void;
}) {
  return (
    <ul className="simple-list">
      {gateway.devices.map(d => (
        <li key={d.id} className="guest-row">
          <div className="guest-row__head">
            <span className="simple-device__text">
              <span className="simple-device__name">{d.name}</span>
              <span><StatePill tone={d.state === 'online' ? 'on' : d.state === 'paused' ? 'warn' : 'off'}>{STATE_TEXT[d.state]}</StatePill></span>
            </span>
            <div className="pause-buttons">
            {gateway.can_switch && d.state !== 'paused' && (
              <button type="button" className="simple-link btn-go" disabled={busy} aria-label={`Internet für ${d.name} pausieren`} onClick={() => onSet(d.id, true)}>Pausieren</button>
            )}
            {gateway.can_switch && d.state !== 'online' && (
              <button type="button" className={d.state === 'paused' ? 'simple-link btn-go' : 'simple-link'} disabled={busy} aria-label={`Internet für ${d.name} freigeben`} onClick={() => onSet(d.id, false)}>Freigeben</button>
            )}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}

/** Chosen devices first (also when they are not connected), then the rest. */
export function choices(gateway: PauseGateway): Array<PauseChoice & { chosen: boolean; privateMac: boolean }> {
  const candidates = gateway.candidates ?? [];
  const chosen = gateway.devices.filter(d => d.mac).map(d => ({
    mac: d.mac as string, name: d.name, chosen: true,
    privateMac: candidates.some(c => c.mac === d.mac && c.private_mac),
  }));
  const known = new Set(chosen.map(d => d.mac));
  return [...chosen, ...candidates.filter(c => !known.has(c.mac)).map(c => ({
    mac: c.mac, name: c.name, chosen: false, privateMac: c.private_mac,
  }))];
}

export function ChooseDevices({ gateway, busy, onSave }: {
  gateway: PauseGateway;
  busy: boolean;
  onSave: (devices: PauseChoice[], allUsers: boolean) => void;
}) {
  // Only what was touched is kept while the list refreshes; a save remounts.
  const [edits, setEdits] = useState<Record<string, ReturnType<typeof choices>[number]>>({});
  const listed = choices(gateway);
  const rows = [
    ...listed.map(r => edits[r.mac] ?? r),
    ...Object.values(edits).filter(e => e.chosen && !listed.some(r => r.mac === e.mac)),
  ];
  const [allUsers, setAllUsers] = useState(gateway.all_users === true);
  const edit = (mac: string, change: Partial<ReturnType<typeof choices>[number]>) =>
    setEdits(old => {
      const row = rows.find(r => r.mac === mac);
      return row ? { ...old, [mac]: { ...row, ...change } } : old;
    });
  return (
    <div className="pause-choose">
      {rows.length === 0 && <div className="simple-note">Der Router kennt gerade keine Geräte.</div>}
      {rows.map(r => (
        <div key={r.mac} className="pause-choice">
          <input type="checkbox" id={`pause-${gateway.id}-${r.mac}`} checked={r.chosen} disabled={busy} onChange={e => edit(r.mac, { chosen: e.target.checked })} />
          <label htmlFor={`pause-${gateway.id}-${r.mac}`}>{r.name || 'Gerät ohne Namen'} <span className="pause-mac">{r.mac}</span></label>
          {r.chosen && (
            <input type="text" aria-label={`Name für ${r.mac}`} placeholder="Name" maxLength={64} value={r.name} disabled={busy} onChange={e => edit(r.mac, { name: e.target.value })} />
          )}
          {r.chosen && r.privateMac && (
            <div className="simple-note">Dieses Gerät benutzt eine private MAC-Adresse. Ändert es sie, gilt die Pause nicht mehr. Schalte die private Adresse für dein WLAN am Gerät ab.</div>
          )}
        </div>
      ))}
      <label className="pause-choice">
        <input type="checkbox" checked={allUsers} disabled={busy} onChange={e => setAllUsers(e.target.checked)} />
        <span>Auch andere Benutzer von Home Assistant dürfen schalten</span>
      </label>
      <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => onSave(rows.filter(r => r.chosen).map(({ mac, name }) => ({ mac, name })), allUsers)}>Auswahl speichern</button>
    </div>
  );
}

export function SetupQuestionView({ question, remove, busy, onConfirmKey, onAgree, onCancel }: {
  question: SetupQuestion;
  remove: boolean;
  busy: boolean;
  onConfirmKey: (fingerprint: string) => void;
  onAgree: (approval: string) => void;
  onCancel: () => void;
}) {
  return (
    <div className="pause-setup">
      {'host_key' in question ? (
        <>
          <p>Home Assistant verbindet sich zum ersten Mal per SSH mit diesem Router. Vergleiche den Schlüssel, bevor du ihm vertraust:</p>
          <p className="pause-key">{question.host_key}</p>
          <p className="simple-note">Am Router zeigt ihn der Befehl <code>dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key</code>.</p>
        </>
      ) : (
        <>
          <p>{remove
            ? 'Alle Pausen enden, und diese zwei Dateien werden vom Router gelöscht:'
            : 'Diese zwei Dateien werden auf den Router geschrieben. An seinen Einstellungen ändert sich nichts:'}</p>
          {question.files.map(f => (
            <details key={f.path} className="simple-help">
              <summary>{f.path}</summary>
              <pre className="pause-file">{f.text}</pre>
            </details>
          ))}
        </>
      )}
      <div className="btn-row">
        {'host_key' in question ? (
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => onConfirmKey(question.host_key)}>Schlüssel stimmt</button>
        ) : (
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => onAgree(question.approval)}>
            {remove ? 'Ja, vom Router entfernen' : 'Ja, auf dem Router einrichten'}
          </button>
        )}
        <button type="button" className="simple-link" disabled={busy} onClick={onCancel}>Abbrechen</button>
      </div>
    </div>
  );
}

export function PauseCard({ api, refreshKey }: { api: PauseApi; refreshKey: string }) {
  const [overview, setOverview] = useState<PauseOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [setup, setSetup] = useState<{ gateway: string; remove: boolean; question: SetupQuestion } | null>(null);
  const [saves, setSaves] = useState(0);
  const alive = useRef(true);
  const working = useRef(false);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  // Without an answer the card stays as it is. A refresh that was asked
  // before a tap must not overwrite what the tap brought. One request at a
  // time, the newest answer stays (brand/latestRead.ts).
  const [tick, setTick] = useState(0);
  const load = useMemo(() => () => api.overview(), [api]);
  const hold = useFreshLoad(load, `${refreshKey}|${tick}`, o => { if (alive.current) setOverview(o); });

  // After a saved choice the router is loaded again: ask until it is back.
  const loading = overview?.gateways.some(g => g.error === 'not_ready') === true;
  useEffect(() => {
    if (!loading) return undefined;
    const timer = setInterval(() => setTick(t => t + 1), 3000);
    return () => clearInterval(timer);
  }, [loading]);

  const run = useCallback(async (work: () => Promise<void>) => {
    working.current = true;
    const release = hold();
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      if (alive.current) {
        setError(isUnconfirmed(err) ? UNCONFIRMED_TEXT : pauseErrorText(pauseErrorCode(err)));
        setSetup(null);
      }
      // The state may have changed all the same: show what is known now.
      await api.overview().then(o => { if (alive.current) setOverview(o); }, () => {});
    } finally {
      working.current = false;
      release();
      if (alive.current) setBusy(false);
    }
  }, [api, hold]);

  const ask = (gateway: string, remove: boolean) => run(async () => {
    const question = await api.ask(gateway, remove);
    if (alive.current) setSetup({ gateway, remove, question });
  });

  if (!overview || overview.gateways.length === 0) return null;
  return (
    <section className="simple-card pause-card">
      <h2>Internet-Pause</h2>
      {overview.gateways.map(g => {
        const open = setup?.gateway === g.id ? setup : null;
        return (
          <div key={g.id}>
            {overview.gateways.length > 1 && <h3 className="pause-gateway">{g.name}</h3>}
            {g.enabled && g.error && <div className="guest-error" role="alert">{pauseErrorText(g.error)}</div>}
            {g.enabled && g.devices.length > 0 && (
              <DeviceRows gateway={g} busy={busy} onSet={(d, p) => void run(async () => { const o = await api.set(g.id, d, p); if (alive.current) setOverview(o); })} />
            )}
            {g.enabled && g.devices.length === 0 && g.error !== 'not_released' && <div className="simple-note">Noch kein Gerät ausgewählt.</div>}
            {!g.enabled && (
              <div className="simple-note">Schalte das Internet einzelner Geräte ab, zum Beispiel abends das Tablet. Dafür braucht der Router {g.name} ein kleines Hilfsprogramm.</div>
            )}
            {open ? (
              <SetupQuestionView
                question={open.question}
                remove={open.remove}
                busy={busy}
                onConfirmKey={key => void run(async () => {
                  await api.confirmKey(g.id, key);
                  const question = await api.ask(g.id, open.remove);
                  if (alive.current) setSetup({ ...open, question });
                })}
                onAgree={approval => void run(async () => {
                  const o = await api.run(g.id, approval);
                  if (alive.current) { setOverview(o); setSetup(null); }
                })}
                onCancel={() => setSetup(null)}
              />
            ) : overview.can_manage && !g.enabled && (
              <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => void ask(g.id, false)}>Einrichten</button>
            )}
            {overview.can_manage && g.enabled && !open && g.error !== 'not_ready' && (
              <details className="simple-help">
                <summary>Geräte auswählen und verwalten</summary>
                {g.error !== 'not_released' && <ChooseDevices
                  key={saves}
                  gateway={g}
                  busy={busy}
                  onSave={(devices, all) => void run(async () => {
                    const o = await api.choose(g.id, devices, all);
                    if (alive.current) { setOverview(o); setSaves(n => n + 1); }
                  })}
                />}
                {g.error !== 'not_released' && <button type="button" className="simple-link" disabled={busy} onClick={() => void ask(g.id, false)}>Hilfsprogramm neu einrichten</button>}
                {' '}
                <button type="button" className="simple-link" disabled={busy} onClick={() => void ask(g.id, true)}>Internet-Pause vom Router entfernen</button>
              </details>
            )}
          </div>
        );
      })}
      {busy && <div className="simple-note" role="status">Einen Moment, der Router wird gefragt …</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      <div className="simple-note">{LIMITS}</div>
    </section>
  );
}
