/** VpnView — VPN and DynDNS as an Enterprise tab: every tunnel, every peer, every DDNS entry, all figures. */

import React from 'react';
import { SwitchTable, type SwitchColumn, type SwitchLine } from '../remote/SwitchTable';
import { formatBytes } from '../utils/format';
import type { Ddns, VpnApi, VpnData, VpnTunnel } from './vpnApi';
import { useVpn } from './useVpn';
import { addressText, agoText, allDdns, allTunnels, ddnsReason, ddnsStateText, lastText, peerName, singleEntries, stateText, tunnelTitle, unknownText } from './vpnModel';
import { ACCESS_HINT, accessControl, AccessNotes, entryControl } from './SingleSwitches';
import { VpnDevices } from './VpnDevices';
import { DdnsSwitch, TunnelSwitch } from './VpnSwitches';

const COLUMNS: SwitchColumn[] = [
  { label: 'Gegenstelle' }, { label: 'Zustand' }, { label: 'Letzter Handshake' }, { label: 'Empfangen' }, { label: 'Gesendet' },
];
const ADMIN_COLUMNS: SwitchColumn[] = [{ label: 'Endpunkt', rare: true }, { label: 'Erlaubte Netze', rare: true }, { label: 'Keepalive', rare: true }];

const State = ({ on, children }: { on: boolean; children: React.ReactNode }) => <span className={on ? 'vpn-state vpn-state--on' : 'vpn-state'}>{children}</span>;
const Time = ({ at, children }: { at: number | null; children: React.ReactNode }) => <span title={at === null ? undefined : new Date(at * 1000).toLocaleString('de-DE')}>{children}</span>;

interface BlockProps { admin: boolean; checkedAt: number; title: string; api: VpnApi; onDone: () => void }

function Peers({ tunnel, admin, checkedAt, title, api, onDone }: BlockProps & { tunnel: VpnTunnel }) {
  const why = unknownText(tunnel);
  const peers = tunnel.peers ?? [];
  const access = tunnel.access ?? [];
  const lines = peers.map((p, i): SwitchLine => {
    const own = access.find(a => a.id === p.id);
    return {
      key: p.id ?? `${p.name ?? ''}-${i}`,
      control: own ? accessControl(own, api, onDone) : null,
      cells: [
        <>{peerName(p, i)}{own && <AccessNotes access={own} className="switch-sub" />}</>,
        <State on={p.connected === true}>{stateText(p)}</State>,
        <Time at={p.last_handshake}>{lastText(p, checkedAt)}</Time>,
        formatBytes(p.rx), formatBytes(p.tx),
        ...(admin ? [p.endpoint ?? '—', p.allowed_ips?.length ? p.allowed_ips.join(', ') : '—', p.keepalive ? `${p.keepalive} Sek.` : 'aus'] : []),
      ],
    };
  });
  // The running tunnel does not know the ones that are off, and none while it is off itself.
  const others = access.filter(a => !peers.some(p => p.id === a.id)).map((a): SwitchLine => ({
    key: a.id, off: !a.enabled, control: accessControl(a, api, onDone),
    cells: [
      <>{a.name}<AccessNotes access={a} className="switch-sub" /></>,
      <State on={false}>{a.enabled ? 'nicht verbunden' : 'ausgeschaltet'}</State>,
      ...Array.from({ length: 3 + (admin ? ADMIN_COLUMNS.length : 0) }, () => '—'),
    ],
  }));
  const all = [...lines, ...others];
  return (
    <>
      {why && <div className="settings-info">{why}</div>}
      {all.length > 0 && <SwitchTable label={`Gegenstellen von ${title}`} columns={[...COLUMNS, ...(admin ? ADMIN_COLUMNS : [])]} lines={all} />}
      {all.length === 0 && !why && (
        <div className="settings-info">{tunnel.up ? 'Keine Gegenstelle eingerichtet.' : 'Der Tunnel ist aus. Ob Gegenstellen eingerichtet sind, zeigt der Router dann nicht.'}</div>
      )}
      {tunnel.switch && tunnel.access === null && <div className="settings-info">{ACCESS_HINT}</div>}
    </>
  );
}

const DDNS_COLUMNS: SwitchColumn[] = [{ label: 'Eintrag' }, { label: 'Zustand' }, { label: 'Letzte Meldung' }, { label: 'Zeigt auf deinen Anschluss' }];
const DDNS_ADMIN_COLUMNS: SwitchColumn[] = [{ label: 'Internet-Name' }, { label: 'Gemeldete Adresse', rare: true }];

function DdnsEntries({ ddns, admin, checkedAt, title, api, onDone }: BlockProps & { ddns: Ddns }) {
  const single = singleEntries(ddns);
  return (
    <SwitchTable
      label={`Einträge von ${title}`} columns={[...DDNS_COLUMNS, ...(admin ? DDNS_ADMIN_COLUMNS : [])]}
      lines={ddns.entries.map((e, i) => ({
        key: `${e.name ?? ''}-${i}`,
        off: e.state === 'off',
        control: single ? entryControl(e, ddns.name, api, onDone) : null,
        cells: [
          e.name ?? '—',
          <State on={e.state === 'running'}>{ddnsStateText(e)}{e.state === 'problem' && `: ${ddnsReason(e.reason)}`}</State>,
          <Time at={e.last_update}>{e.last_update === null ? 'unbekannt' : agoText(e.last_update, checkedAt)}</Time>,
          addressText(e),
          ...(admin ? [e.domain ?? '—', e.ip ?? '—'] : []),
        ],
      }))}
    />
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
            <Peers tunnel={tunnel} admin={data.admin} checkedAt={data.checked_at} title={title} api={api} onDone={onDone} />
            <TunnelSwitch tunnel={tunnel} api={api} onDone={onDone} singles={false} />
            <VpnDevices router={router.id} tunnel={tunnel} api={api} onDone={onDone} />
          </section>
        );
      })}
      {allDdns(data).map(({ router, ddns }) => {
        const title = `${ddns.name} auf ${router.name}`;
        return (
          <section key={`ddns-${router.id}`} className="settings-card">
            <h3 className="settings-card__heading">{title}</h3>
            <DdnsEntries ddns={ddns} admin={data.admin} checkedAt={data.checked_at} title={title} api={api} onDone={onDone} />
            <DdnsSwitch ddns={ddns} api={api} onDone={onDone} singles={false} />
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
          <button type="button" className="weekly-button btn-go" onClick={() => void reload()}>Noch einmal versuchen</button>
        </div>
      )}
      {!data && !error && <div className="view-empty" role="status">Wird geladen …</div>}
      {data && <Body data={data} api={api} onDone={() => void reload()} />}
    </div>
  );
}
