/** What switching a port forward needs, for the card in "Einfach" and the table in "Experte". */

import React from 'react';
import type { SwitchProps } from '../remote/SwitchControl';
import type { OpeningsApi, OpeningsRouter, PortSwitch } from './openingsApi';

const OFF = 'Aus dem Internet ist der Dienst dahinter dann nicht mehr erreichbar. Das bleibt auch nach einem Neustart des Routers so, bis du wieder einschaltest.';
const ON = 'Der Dienst dahinter ist dann aus dem Internet erreichbar. Schalte nur ein, was du kennst und brauchst.';

export const SILENT = 'Der Dienst dahinter antwortet nicht mehr.';

/** null = the switch is disabled in Home Assistant, or there is none. */
export function portControl(p: PortSwitch | null, api: OpeningsApi, onDone: () => void): SwitchProps | null {
  if (!p?.switch) return null;
  return {
    entity: p.switch, name: `Portfreigabe ${p.name}`, on: p.enabled, offText: OFF, onText: ON, setSwitch: api.setSwitch, timed: true,
    openUntil: p.open_until, onDone,
  };
}

/** Where to switch it on, or that there is nothing to switch. */
export function PortSwitchHint({ router, assistant = false }: { router: OpeningsRouter; assistant?: boolean }) {
  // the assistant asks for the permission itself and is the way to the first one
  if (router.state !== 'ok' || (assistant && !router.switches?.length)) return null;
  if (router.switches === null) {
    return (
      <div className="simple-note">
        Du kannst Portfreigaben auch hier ein- und ausschalten. Dafür in Home Assistant unter „Einstellungen“ → „Geräte &amp; Dienste“ →
        „OpenWrt Router“ beim Router {router.name} die Option „Portfreigaben schalten, anlegen und löschen“ einschalten.
      </div>
    );
  }
  if (router.switches.length === 0) return <div className="simple-note">Auf {router.name} gibt es keine Portfreigabe zum Schalten.</div>;
  return router.switches.some(s => !s.switch)
    ? <div className="simple-note">Fehlt ein Knopf, ist der Schalter in Home Assistant deaktiviert.</div> : null;
}
