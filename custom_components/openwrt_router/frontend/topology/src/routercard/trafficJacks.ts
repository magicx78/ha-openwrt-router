/**
 * trafficJacks.ts — which Traffic Analytics port rows the detail panel shows.
 *
 * The traffic module measures every interface of a router, also lo and the
 * Wi-Fi interfaces (phy0-ap0 …), which have no link speed and only showed
 * "Link-Geschwindigkeit unbekannt". The detail panel lists the sockets only,
 * by the same rule as the router card (isJackPort).
 */

import type { PortStat } from '../types';
import { isJackPort } from './routerCardModel';

/** Predicate for routerTrafficRows: true for a traffic port name that is a socket of this router. */
export function trafficJackFilter(portStats: readonly PortStat[] | undefined): (name: string) => boolean {
  const all = (portStats ?? []).filter(p => p && typeof p.name === 'string');
  return name => {
    const key = name.trim().toLowerCase();
    const port = all.find(p => p.name.trim().toLowerCase() === key) ?? ({ name } as PortStat);
    return isJackPort(port, all);
  };
}
