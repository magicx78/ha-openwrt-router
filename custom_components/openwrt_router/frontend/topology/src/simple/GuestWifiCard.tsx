/**
 * GuestWifiCard — guest networks, and on tap the QR code guests scan to join.
 * The password is asked for on that tap only, kept in this component's state
 * and dropped again after two minutes, on "Ausblenden" and on leaving.
 */

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { encode } from 'uqr';
import { StatePill } from '../brand/Controls';
import { guestErrorText, type GuestAccess, type GuestApi, type GuestList, type GuestNetwork } from './guestApi';

export const HIDE_AFTER_MS = 120_000;
/** Quiet zone of the QR standard: four modules on each side. */
const QUIET = 4;

/** The code as one SVG path; made in the browser, nothing is sent anywhere. */
export function qrPath(text: string): { size: number; path: string } {
  const { data, size } = encode(text, { ecc: 'M', border: QUIET });
  let path = '';
  data.forEach((row, y) => row.forEach((dark, x) => { if (dark) path += `M${x} ${y}h1v1h-1z`; }));
  return { size, path };
}

export function QrCode({ text, label }: { text: string; label: string }) {
  const { size, path } = useMemo(() => qrPath(text), [text]);
  return (
    <svg className="guest-qr" viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label} shapeRendering="crispEdges">
      <rect width={size} height={size} className="guest-qr__light" />
      <path d={path} className="guest-qr__dark" />
    </svg>
  );
}

export function guestState(active: boolean | null): string {
  return active === null ? 'Zustand unbekannt' : active ? 'An' : 'Ausgeschaltet';
}

export function AccessPanel({ access, onHide }: { access: GuestAccess; onHide: () => void }) {
  return (
    <div className="guest-access">
      <QrCode text={access.qr} label={`QR-Code für das WLAN ${access.ssid}`} />
      <div className="guest-access__text">
        <p>Mit der Kamera des Handys scannen und „Verbinden“ antippen.</p>
        <dl>
          <dt>WLAN-Name</dt><dd>{access.ssid}</dd>
          <dt>Passwort</dt>
          <dd className={access.password === null ? undefined : 'guest-access__password'}>{access.password ?? 'Keines, das WLAN ist offen'}</dd>
        </dl>
        <button type="button" className="simple-link" onClick={onHide}>Ausblenden</button>
        <p className="simple-note">Verschwindet nach zwei Minuten von selbst.</p>
      </div>
    </div>
  );
}

interface RowProps {
  network: GuestNetwork;
  canManage: boolean;
  access: GuestAccess | null;
  busy: boolean;
  onShow: () => void;
  onHide: () => void;
  onRelease: (allUsers: boolean) => void;
  onWithdraw: () => void;
}

export function GuestRow({ network, canManage, access, busy, onShow, onHide, onRelease, onWithdraw }: RowProps) {
  return (
    <li className="guest-row">
      <div className="guest-row__head">
        <span className="simple-device__text">
          <span className="simple-device__name">{network.ssid}</span>
          <span><StatePill tone={network.active ? 'on' : 'off'}>{guestState(network.active)}</StatePill></span>
        </span>
        {network.can_show && !access && (
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={onShow}>QR-Code zeigen</button>
        )}
        {canManage && !network.released && (
          <button type="button" className="simple-link btn-go" disabled={busy} onClick={() => onRelease(false)}>QR-Code freigeben</button>
        )}
      </div>
      {access && network.active === false && (
        <div className="simple-note">Dieses WLAN ist gerade ausgeschaltet. Verbinden geht erst, wenn es an ist.</div>
      )}
      {access && <AccessPanel access={access} onHide={onHide} />}
      {!canManage && !network.can_show && (
        <div className="simple-note">Ein Administrator kann den QR-Code hier für dich freigeben.</div>
      )}
      {canManage && network.released && (
        <div className="guest-manage">
          <label>
            <input type="checkbox" checked={network.all_users === true} disabled={busy} onChange={e => onRelease(e.target.checked)} />
            Auch andere Benutzer des Panels dürfen den QR-Code zeigen
          </label>
          <button type="button" className="simple-link" disabled={busy} onClick={onWithdraw}>Freigabe zurücknehmen</button>
        </div>
      )}
    </li>
  );
}

export function GuestWifiCard({ api }: { api: GuestApi }) {
  const [list, setList] = useState<GuestList | null>(null);
  const [access, setAccess] = useState<GuestAccess | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [other, setOther] = useState('');
  const [sure, setSure] = useState(false);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    // Without a list there is simply no card; the rest of the page works on.
    api.list().then(l => { if (alive.current) setList(l); }, () => {});
    return () => { alive.current = false; };
  }, [api]);

  useEffect(() => {
    if (!access) return undefined;
    const timer = setTimeout(() => setAccess(null), HIDE_AFTER_MS);
    return () => clearTimeout(timer);
  }, [access]);

  const run = async <T,>(work: () => Promise<T>, done: (result: T) => void) => {
    setBusy(true);
    setError(null);
    setAccess(null);
    try {
      const result = await work();
      if (alive.current) done(result);
    } catch (err) {
      if (alive.current) setError(guestErrorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  };

  const others = list?.others ?? [];
  if (!list || (list.networks.length === 0 && others.length === 0)) return null;
  return (
    <section className="simple-card">
      <h2>Gäste-WLAN</h2>
      {list.networks.length === 0 && (
        <div className="simple-note">Kein WLAN ist als Gäste-WLAN zu erkennen. Heißt deines anders, wähle es unten aus.</div>
      )}
      <ul className="simple-list">
        {list.networks.map(n => (
          <GuestRow
            key={n.ssid}
            network={n}
            canManage={list.can_manage}
            access={access?.ssid === n.ssid ? access : null}
            busy={busy}
            onShow={() => void run(() => api.show(n.ssid), setAccess)}
            onHide={() => setAccess(null)}
            onRelease={all => void run(() => api.release(n.ssid, { all_users: all, confirmed: true }), setList)}
            onWithdraw={() => void run(() => api.withdraw(n.ssid), setList)}
          />
        ))}
      </ul>
      {busy && <div className="simple-note" role="status">Einen Moment, die Router werden gefragt …</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      {list.can_manage && others.length > 0 && (
        <details className="simple-help">
          <summary>Mein Gäste-WLAN heißt anders</summary>
          <div className="guest-other">
            <select aria-label="WLAN auswählen" value={other} onChange={e => { setOther(e.target.value); setSure(false); }}>
              <option value="">WLAN auswählen</option>
              {others.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
            <label>
              <input type="checkbox" checked={sure} onChange={e => setSure(e.target.checked)} />
              Das ist ein eigenes WLAN für Gäste, nicht unser normales WLAN
            </label>
            <button
              type="button"
              className="simple-link btn-go"
              disabled={busy || !sure || !others.includes(other)}
              onClick={() => void run(() => api.release(other, { all_users: false, confirmed: true }), l => { setList(l); setOther(''); setSure(false); })}
            >
              QR-Code freigeben
            </button>
          </div>
        </details>
      )}
    </section>
  );
}
