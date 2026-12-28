/** PortSwitches — the existing port forwards of a router, each with a button (both views). */

import React from 'react';
import { SwitchControl } from '../remote/SwitchControl';
import type { OpeningsApi, OpeningsRouter } from './openingsApi';

const OFF = 'Aus dem Internet ist der Dienst dahinter dann nicht mehr erreichbar. Das bleibt auch nach einem Neustart des Routers so, bis du wieder einschaltest.';
const ON = 'Der Dienst dahinter ist dann aus dem Internet erreichbar. Schalte nur ein, was du kennst und brauchst.';

export function PortSwitches({ router, api, onDone }: { router: OpeningsRouter; api: OpeningsApi; onDone: () => void }) {
  if (router.state !== 'ok') return null;
  if (router.switches === null) {
    return (
      <div className="simple-note">
        Du kannst Portfreigaben auch hier ein- und ausschalten. Dafür in Home Assistant unter „Einstellungen“ → „Geräte &amp; Dienste“ →
        „OpenWrt Router“ beim Router {router.name} die Option „Portfreigaben als Schalter“ einschalten.
      </div>
    );
  }
  if (router.switches.length === 0) return <div className="simple-note">Auf {router.name} gibt es keine Portfreigabe zum Schalten.</div>;
  return (
    <ul className="remote-ports" aria-label={`Portfreigaben auf ${router.name} schalten`}>
      {router.switches.map(p => (
        <li key={`${p.origin}-${p.section}`}>
          <div className="remote-ports__name">{p.name}</div>
          <div className="simple-note">
            {p.enabled ? 'Eingeschaltet' : 'Ausgeschaltet'}
            {p.silent && '. Der Dienst dahinter antwortet nicht mehr'}
          </div>
          {p.switch
            ? <SwitchControl entity={p.switch} name={`Portfreigabe ${p.name}`} on={p.enabled} offText={OFF} onText={ON} setSwitch={api.setSwitch} timed openUntil={p.open_until} onDone={onDone} />
            : <div className="simple-note">Der Schalter ist in Home Assistant deaktiviert.</div>}
        </li>
      ))}
    </ul>
  );
}
