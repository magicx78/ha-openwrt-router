/** VpnCard — the VPN in "Einfach": does it stand, who is connected? Absent without a VPN. */

import React from 'react';
import { TermLabel } from '../glossary/Glossary';
import type { VpnApi, VpnData } from './vpnApi';
import { useVpn } from './useVpn';
import { allTunnels, tunnelHead, tunnelTitle } from './vpnModel';

const SIGN = { ok: '✓', warn: '!', unknown: '?' } as const;

export function VpnCard({ api, initial = null }: { api: VpnApi; initial?: VpnData | null }) {
  const { data, error } = useVpn(api, initial);
  const tunnels = data ? allTunnels(data) : [];
  // Nothing known about a VPN: no card, also no error about something most homes do not have.
  if (!data || tunnels.length === 0) return null;
  return (
    <section className="simple-card vpn">
      <h2><TermLabel text="VPN" /></h2>
      <div className="simple-note">Der verschlüsselte Weg von unterwegs oder von einem anderen Ort in dein Netz.</div>
      {error && <div className="simple-note" role="status">{error} Angezeigt wird der letzte Stand.</div>}
      <ul className="simple-list">
        {tunnels.map(({ router, tunnel }) => {
          const head = tunnelHead(tunnel);
          return (
            <li key={`${router.id}-${tunnel.name}`} className={`simple-problem simple-tone--${head.tone}`}>
              <span className="simple-sign" aria-hidden="true">{SIGN[head.tone]}</span>
              <div>
                {tunnels.length > 1 && <div className="simple-problem__names">{tunnelTitle(data, router, tunnel)}</div>}
                <div className="simple-problem__title">{head.title}</div>
                {head.names && <div className="simple-problem__names">{head.names}</div>}
                {head.advice && <div className="simple-problem__advice">{head.advice}</div>}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
