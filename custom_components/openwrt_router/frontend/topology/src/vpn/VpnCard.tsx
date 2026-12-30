/** VpnCard — "Einfach": does the VPN stand, who is connected, does DuckDNS run? Absent without either. */

import React from 'react';
import { TermLabel } from '../glossary/Glossary';
import type { VpnApi, VpnData } from './vpnApi';
import { useVpn } from './useVpn';
import { allDdns, allTunnels, ddnsHead, tunnelHead, tunnelTitle, type VpnHead } from './vpnModel';
import { VpnDevices } from './VpnDevices';
import { DdnsSwitch, TunnelSwitch } from './VpnSwitches';

const SIGN = { ok: '✓', warn: '!', unknown: '?' } as const;

function Item({ head, title, children }: { head: VpnHead; title: string | null; children: React.ReactNode }) {
  return (
    <li className={`simple-problem simple-tone--${head.tone}`}>
      <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
      <div>
        {title && <div className="simple-problem__names">{title}</div>}
        <div className="simple-problem__title">{head.title}</div>
        {head.names && <div className="simple-problem__names">{head.names}</div>}
        {head.advice && <div className="simple-problem__advice">{head.advice}</div>}
        {children}
      </div>
    </li>
  );
}

const Plain = ({ children }: { children: React.ReactNode }) => <>{children}</>;

interface Props {
  api: VpnApi;
  initial?: VpnData | null;
  /** Wraps each of the two cards, so "Einfach" can show VPN and DynDNS as lines of their own. */
  wrap?: React.ComponentType<{ topic: 'vpn' | 'ddns'; children: React.ReactNode }>;
}

export function VpnCard({ api, initial = null, wrap: Wrap = Plain }: Props) {
  const { data, error, reload } = useVpn(api, initial);
  // Nothing known about a VPN: no card, also no error about something most homes do not have.
  if (!data) return null;
  const tunnels = allTunnels(data);
  const ddns = allDdns(data);
  const again = () => void reload();
  const old = error && <div className="simple-note" role="status">{error} Angezeigt wird der letzte Stand.</div>;
  return (
    <>
      {tunnels.length > 0 && (
        <Wrap topic="vpn">
        <section className="simple-card vpn">
          <h2><TermLabel text="VPN" /></h2>
          <div className="simple-note">Der verschlüsselte Weg von unterwegs oder von einem anderen Ort in dein Netz.</div>
          {old}
          <ul className="simple-list">
            {tunnels.map(({ router, tunnel }) => (
              <Item key={`${router.id}-${tunnel.name}`} head={tunnelHead(tunnel)} title={tunnels.length > 1 ? tunnelTitle(data, router, tunnel) : null}>
                <TunnelSwitch tunnel={tunnel} api={api} onDone={again} />
                <VpnDevices router={router.id} tunnel={tunnel} api={api} onDone={again} />
              </Item>
            ))}
          </ul>
        </section>
        </Wrap>
      )}
      {ddns.length > 0 && (
        <Wrap topic="ddns">
        <section className="simple-card ddns">
          <h2><TermLabel text="DynDNS" /></h2>
          <div className="simple-note">Ein fester Internet-Name für deinen Anschluss, zum Beispiel für das VPN.</div>
          {old}
          <ul className="simple-list">
            {ddns.map(({ router, ddns: d }) => (
              <Item key={router.id} head={ddnsHead(d)} title={ddns.length > 1 ? router.name : null}>
                <DdnsSwitch ddns={d} api={api} onDone={again} />
              </Item>
            ))}
          </ul>
        </section>
        </Wrap>
      )}
    </>
  );
}
