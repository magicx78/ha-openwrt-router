/**
 * VpnDevices — a new phone or laptop for the VPN: name it, scan the code, done;
 * and take one away again. The code holds the device's private key. It comes
 * once, stays in this component's state only and is dropped on "Fertig", after
 * ten minutes and on leaving the page.
 */

import React, { useEffect, useRef, useState } from 'react';
import { QrCode } from '../simple/GuestWifiCard';
import type { NewDevice, VpnApi, VpnTunnel } from './vpnApi';
import { deviceErrorText } from './vpnModel';

export const HIDE_AFTER_MS = 600_000;

export function DeviceAccess({ device, onHide }: { device: NewDevice; onHide: () => void }) {
  return (
    <div className="guest-access">
      <QrCode text={device.config} label={`QR-Code für ${device.name}`} />
      <div className="guest-access__text">
        <ol className="vpn-steps">
          <li>Auf dem neuen Gerät die App „WireGuard“ installieren.</li>
          <li>In der App auf „+“ und „Von QR-Code scannen“ tippen, dann diesen Code scannen.</li>
          <li>Zum Testen das WLAN ausschalten und in der App verbinden.</li>
        </ol>
        <p><strong>Zeige diesen Code niemandem.</strong> Wer ihn hat, kommt in dein Netz. Er erscheint nur dieses eine Mal.</p>
        <p><a className="simple-link" download="wireguard.conf" href={`data:text/plain;charset=utf-8,${encodeURIComponent(device.config)}`}>Als Datei speichern</a></p>
        <p className="simple-note">Die Datei ist für einen Laptop. Lösche sie danach.</p>
        <button type="button" className="simple-link btn-go" onClick={onHide}>Fertig, Code ausblenden</button>
      </div>
    </div>
  );
}

interface Props {
  router: string;
  tunnel: VpnTunnel;
  api: VpnApi;
  /** Ask for the list again. */
  onDone: () => void;
}

export function VpnDevices({ router, tunnel, api, onDone }: Props) {
  const info = tunnel.devices;
  const [name, setName] = useState('');
  const [host, setHost] = useState<string | null>(null);
  const [everything, setEverything] = useState(false);
  const [device, setDevice] = useState<NewDevice | null>(null);
  const [sure, setSure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  useEffect(() => {
    if (!device) return undefined;
    const timer = setTimeout(() => setDevice(null), HIDE_AFTER_MS);
    return () => clearTimeout(timer);
  }, [device]);

  if (!info || (!info.allowed && info.made_here.length === 0 && !tunnel.up)) return null;
  const address = host ?? info.hosts[0] ?? '';

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      if (alive.current) setError(deviceErrorText(err));
    } finally {
      if (alive.current) { setBusy(false); onDone(); }
    }
  };
  const add = () => run(async () => {
    const made = await api.addDevice({ router, tunnel: tunnel.name, name: name.trim(), host: address.trim(), everything });
    if (alive.current) { setDevice(made); setName(''); }
  });
  const remove = (id: string) => run(async () => {
    await api.removeDevice({ router, id });
    if (alive.current) setSure(null);
  });

  return (
    <details className="simple-help vpn-devices">
      <summary>Neues Handy oder Laptop ins VPN holen</summary>
      {device && <DeviceAccess device={device} onHide={() => setDevice(null)} />}
      {!device && !info.allowed && (
        <p>Das ist ab Werk ausgeschaltet. Einschalten: „Einstellungen“ → „Geräte &amp; Dienste“ → „OpenWrt Router“ → bei diesem Router „Konfigurieren“ → „Neue Geräte ins VPN holen“.</p>
      )}
      {!device && info.allowed && !tunnel.up && <p>Schalte das VPN zuerst ein.</p>}
      {!device && info.allowed && tunnel.up && (
        <form className="vpn-form" onSubmit={e => { e.preventDefault(); void add(); }}>
          <label>
            Name des Geräts
            <input type="text" value={name} maxLength={40} required placeholder="Handy von Anna" onChange={e => setName(e.target.value)} />
          </label>
          <label>
            Internet-Name deines Anschlusses
            <input type="text" value={address} required list={`hosts-${router}-${tunnel.name}`} placeholder="meinname.duckdns.org" onChange={e => setHost(e.target.value)} />
            <datalist id={`hosts-${router}-${tunnel.name}`}>{info.hosts.map(h => <option key={h} value={h} />)}</datalist>
          </label>
          <label className="vpn-form__check">
            <input type="checkbox" checked={everything} onChange={e => setEverything(e.target.checked)} />
            Alles über zu Hause leiten, auch das Surfen (sicherer in fremden WLANs)
          </label>
          <button type="submit" className="simple-link btn-go" disabled={busy}>QR-Code erstellen</button>
        </form>
      )}
      {busy && <div className="simple-note" role="status">Einen Moment, der Router wird gefragt …</div>}
      {error && <div className="guest-error" role="alert">{error}</div>}
      {info.made_here.length > 0 && (
        <>
          <p>Hier angelegt. Ist ein Gerät verloren oder verkauft, entferne es:</p>
          <ul className="simple-list">
            {info.made_here.map(d => (
              <li key={d.id} className="vpn-device">
                <span>{d.name}{d.created ? <span className="simple-note"> seit {new Date(d.created * 1000).toLocaleDateString('de-DE')}</span> : null}</span>
                {sure === d.id ? (
                  <span className="btn-row">
                    <button type="button" className="simple-link btn-danger" disabled={busy} onClick={() => void remove(d.id)}>Ja, aussperren</button>
                    <button type="button" className="simple-link" onClick={() => setSure(null)}>Abbrechen</button>
                  </span>
                ) : (
                  <button type="button" className="simple-link" disabled={busy} aria-label={`${d.name} entfernen`} onClick={() => setSure(d.id)}>Entfernen</button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </details>
  );
}
