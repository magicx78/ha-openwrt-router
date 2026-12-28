/**
 * DhcpCard — "Adressen im Netz" in "Einfach": does every device get its
 * address, what is wrong, and one switch per device for always the same one.
 */

import React, { useState } from 'react';
import type { DhcpApi, DhcpNetwork, DhcpState } from './dhcpApi';
import { byName, byTone, headline, networkName, routerNote, runShownBelow } from './dhcpModel';
import { Ask, DeviceLine, Findings, Head, Permission, RunPanel, SearchButton } from './DhcpParts';
import { useDhcp, type Dhcp } from './useDhcp';

const FIRST = 6;

function NetworkDevices({ network, dhcp, heading }: { network: DhcpNetwork; dhcp: Dhcp; heading: boolean }) {
  const [all, setAll] = useState(false);
  const devices = byName(network.devices);
  const running = dhcp.state?.run?.key;
  const name = networkName(network);
  if (devices.length === 0) return heading ? <><h3>{name}</h3><p className="simple-note">Gerade ist hier kein Gerät bekannt.</p></> : null;
  return (
    <div>
      <h3>{heading ? name : 'Immer dieselbe Adresse'}</h3>
      <ul className="dhcp-devices">
        {devices.filter((d, i) => all || i < FIRST || d.mac === running).map(d => (
          <DeviceLine key={d.mac} device={d} served={network.served} dhcp={dhcp} at={`card-${network.id}-${d.mac}`} />
        ))}
      </ul>
      {devices.length > FIRST && (
        <button type="button" className="simple-link" aria-expanded={all} onClick={() => setAll(a => !a)}>
          {all ? 'Weniger anzeigen' : `Alle ${devices.length} Geräte anzeigen`}
        </button>
      )}
    </div>
  );
}

export function DhcpCard({ api, initial = null }: { api: DhcpApi; initial?: DhcpState | null }) {
  const dhcp = useDhcp(api, initial);
  const { state } = dhcp;
  if (!api.isAdmin() || !state || state.routers.length === 0) return null;
  const head = headline(state);
  const note = routerNote(state);
  const findings = byTone(state.networks.flatMap(n => n.findings));
  return (
    <section className="simple-card dhcp">
      <h2>Adressen im Netz</h2>
      <Findings findings={findings} state={state} dhcp={dhcp} at="card" />
      {(findings.length === 0 || findings[0].tone === 'info') && <Head tone={head.tone} text={head.text} />}
      <p className="simple-note">
        Jedes Gerät braucht im Netz eine eigene Adresse, dein Router verteilt sie. Drucker, Kameras oder ein Server sollen oft immer
        dieselbe haben: Schalte das hier beim Gerät ein.
      </p>
      <Permission dhcp={dhcp} />
      <Ask at="page" dhcp={dhcp} />
      {!runShownBelow(state) && <RunPanel dhcp={dhcp} />}
      {state.networks.map(n => <NetworkDevices key={n.id} network={n} dhcp={dhcp} heading={state.networks.length > 1} />)}
      {note && <p className="simple-note">{note}</p>}
      <SearchButton dhcp={dhcp} />
    </section>
  );
}
