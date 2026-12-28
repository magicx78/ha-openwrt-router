/** VpnView — VPN and DynDNS as an Enterprise tab: every tunnel, every peer, every DDNS entry, all figures. */

import React from 'react';
import { TermLabel } from '../glossary/Glossary';
import { formatBytes } from '../utils/format';
import type { Ddns, VpnApi, VpnData, VpnPeer, VpnTunnel } from './vpnApi';
import { useVpn } from './useVpn';
import { addressText, agoText, allDdns, allTunnels, ddnsReason, ddnsStateText, lastText, peerName, stateText, tunnelTitle, unknownText } from './vpnModel';
import { VpnDevices } from './VpnDevices';
import { DdnsSwitch, TunnelSwitch } from './VpnSwitches';

const COLUMNS = ['Gegenstelle', 'Zustand', 'Letzter Handshake', 'Empfangen', 'Gesendet'];
const ADMIN_COLUMNS = ['Endpunkt', 'Erlaubte Netze', 'Keepalive'];

const stateClass = (peer: VpnPeer): string => (peer.connected ? 'vpn-state vpn-state--on' : 'vpn-state');

function Peers({ tunnel, admin, checkedAt, title }: { tunnel: VpnTunnel; admin: boolean; checkedAt: number; title: string }) {
  const why = unknownText(tunnel);
  if (why) return <div className="settings-info">{why}</div>;
  const peers = tunnel.peers ?? [];
  if (peers.length === 0) {
    return <div className="settings-info">{tunnel.up ? 'Keine Gegenstelle eingerichtet.' : 'Der Tunnel ist aus. Ob Gegenstellen eingerichtet sind, zeigt der Router dann nicht.'}</div>;
  }
  return (
    <div className="weekly-scroll" role="region" aria-label={`Gegenstellen von ${title}`} tabIndex={0}>
      <table className="weekly-table">
        <thead>
          <tr>{[...COLUMNS, ...(admin ? ADMIN_COLUMNS : [])].map(c => <th key={c} scope="col"><TermLabel text={c} /></th>)}</tr>
        </thead>
        <tbody>
          {peers.map((p, i) => (
            <tr key={`${p.key_hint ?? p.name ?? ''}-${i}`}>
              <th scope="row">{peerName(p, i)}</th>
              <td className={stateClass(p)}>{stateText(p)}</td>
              <td title={p.last_handshake === null ? undefined : new Date(p.last_handshake * 1000).toLocaleString('de-DE')}>{lastText(p, checkedAt)}</td>
              <td>{formatBytes(p.rx)}</td>
              <td>{formatBytes(p.tx)}</td>
              {admin && (
                <>
                  <td>{p.endpoint ?? '—'}</td>
                  <td>{p.allowed_ips?.length ? p.allowed_ips.join(', ') : '—'}</td>
                  <td>{p.keepalive ? `${p.keepalive} Sek.` : 'aus'}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const DDNS_COLUMNS = ['Eintrag', 'Zustand', 'Letzte Meldung', 'Zeigt auf deinen Anschluss'];
const DDNS_ADMIN_COLUMNS = ['Internet-Name', 'Gemeldete Adresse'];

function DdnsEntries({ ddns, admin, checkedAt, title }: { ddns: Ddns; admin: boolean; checkedAt: number; title: string }) {
  return (
    <div className="weekly-scroll" role="region" aria-label={`Einträge von ${title}`} tabIndex={0}>
      <table className="weekly-table">
        <thead>
          <tr>{[...DDNS_COLUMNS, ...(admin ? DDNS_ADMIN_COLUMNS : [])].map(c => <th key={c} scope="col">{c}</th>)}</tr>
        </thead>
        <tbody>
          {ddns.entries.map((e, i) => (
            <tr key={`${e.name ?? ''}-${i}`}>
              <th scope="row">{e.name ?? '—'}</th>
              <td className={e.state === 'running' ? 'vpn-state vpn-state--on' : 'vpn-state'}>{ddnsStateText(e)}{e.state === 'problem' && `: ${ddnsReason(e.reason)}`}</td>
              <td title={e.last_update === null ? undefined : new Date(e.last_update * 1000).toLocaleString('de-DE')}>{e.last_update === null ? 'unbekannt' : agoText(e.last_update, checkedAt)}</td>
              <td>{addressText(e)}</td>
              {admin && (
                <>
                  <td>{e.domain ?? '—'}</td>
                  <td>{e.ip ?? '—'}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function upText(tunnel: VpnTunnel): string {
  if (tunnel.up === null) return 'Zustand unbekannt';
  if (tunnel.up) return 'Tunnel an';
  return tunnel.problem ? 'Tunnel gestört: Er sollte laufen, ist aber nicht aktiv' : 'Tunnel aus';
}

function Body({ data, api, onDone }: { data: VpnData; api: VpnApi; onDone: () => void }) {
  const tunnels = allTunnels(data);
  const unclear = data.routers.filter(r => !r.known).map(r => r.name);
  return (
    <>
      {tunnels.length === 0 && (
        <div className="settings-info">Auf keinem Router wurde ein WireGuard-Tunnel gefunden. Andere VPN-Arten wie OpenVPN zeigt dieser Tab nicht.</div>
      )}
      {unclear.length > 0 && (
        <div className="weekly-gaps">Nicht bekannt, ob es dort WireGuard gibt: {unclear.join(', ')}. Home Assistant darf die Schnittstellen nur eingeschränkt lesen.</div>
      )}
      {tunnels.map(({ router, tunnel }) => {
        const title = tunnelTitle(data, router, tunnel);
        const on = tunnel.peers?.filter(p => p.connected).length;
        return (
          <section key={`${router.id}-${tunnel.name}`} className="settings-card">
            <h3 className="settings-card__heading">{title}</h3>
            <div className="vpn-line">
              <span className={tunnel.up ? 'vpn-state vpn-state--on' : 'vpn-state'}>{upText(tunnel)}</span>
              {tunnel.up && on !== undefined && <span>{on} von {tunnel.peers?.length} verbunden</span>}
              {tunnel.listen_port ? <span>Port {tunnel.listen_port}</span> : null}
            </div>
            <Peers tunnel={tunnel} admin={data.admin} checkedAt={data.checked_at} title={title} />
            <TunnelSwitch tunnel={tunnel} api={api} onDone={onDone} />
            <VpnDevices router={router.id} tunnel={tunnel} api={api} onDone={onDone} />
          </section>
        );
      })}
      {allDdns(data).map(({ router, ddns }) => {
        const title = `${ddns.name} auf ${router.name}`;
        return (
          <section key={`ddns-${router.id}`} className="settings-card">
            <h3 className="settings-card__heading">{title}</h3>
            <DdnsEntries ddns={ddns} admin={data.admin} checkedAt={data.checked_at} title={title} />
            <DdnsSwitch ddns={ddns} api={api} onDone={onDone} />
          </section>
        );
      })}
      <div className="settings-info">
        „Verbunden“ heißt: letzter Handshake vor höchstens 3 Minuten. Ein Handy ohne Datenverkehr gilt deshalb als nicht
        verbunden, das ist kein Fehler. Die Mengen zählt der Router seit dem Start des Tunnels, aus seiner Sicht.
        Private und geteilte Schlüssel liest Home Assistant nicht aus. Das ganze VPN oder alle DynDNS-Einträge
        auszuschalten gilt nur bis zum nächsten Neustart des Routers, so sperrst du dich nicht dauerhaft aus. Einen
        einzelnen Zugang oder Eintrag auszuschalten gilt, bis du ihn wieder einschaltest.
      </div>
      <div className="settings-info">Stand {new Date(data.checked_at * 1000).toLocaleTimeString('de-DE')} Uhr, wird jede Minute erneuert.</div>
    </>
  );
}

export function VpnView({ api, initial = null }: { api: VpnApi; initial?: VpnData | null }) {
  const { data, error, reload } = useVpn(api, initial);
  return (
    <div className="weekly weekly--expert vpn--expert">
      {error && (
        <div className="weekly-gaps" role="status">
          <p>{error} {data && 'Angezeigt wird der letzte Stand.'}</p>
          <button type="button" className="weekly-button" onClick={() => void reload()}>Noch einmal versuchen</button>
        </div>
      )}
      {!data && !error && <div className="view-empty" role="status">Wird geladen …</div>}
      {data && <Body data={data} api={api} onDone={() => void reload()} />}
    </div>
  );
}
