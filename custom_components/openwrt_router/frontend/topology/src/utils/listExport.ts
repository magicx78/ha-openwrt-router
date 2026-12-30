/** What "CSV" writes for Clients, Geräte and Alarme: the values already on screen, no router call. */

import type { AccessPoint, Client, Gateway, TopologyData } from '../types';
import type { Problems } from '../useAlerts';
import { statusLabel } from '../components/StatusDot';
import type { CsvCell } from './csv';

type Table = CsvCell[][];

/** The name the lists show. */
export const shownName = (c: Client): string => (c.name !== c.mac ? c.name : c.hostname || c.mac);
export const knownSignal = (c: Client): number | undefined => (c.signalKnown !== false && c.signal ? c.signal : undefined);

export const uplinkLabel = (ap: AccessPoint): string =>
  ap.uplinkType === 'wired' ? 'LAN-Kabel'
    : ap.uplinkType === 'repeater' ? 'WLAN Repeater'
      : ap.uplinkType === 'router_uplink' ? 'Router-Uplink' : 'WiFi Mesh';

/** Only a measured WLAN backhaul has a signal; a cable has none. */
export const uplinkSignal = (ap: AccessPoint): number | undefined =>
  (ap.status !== 'offline' && ap.backhaulSignalKnown ? ap.backhaulSignal : undefined);

/** Owner and note of a device stay out: only administrators see them. */
export function clientTable(clients: Client[], apName: (id: string) => string): Table {
  return [
    ['Name', 'Name im Netzwerk', 'IP-Adresse', 'MAC-Adresse', 'Hersteller', 'Access Point', 'Band', 'Signal (dBm)', 'Status', 'VLAN', 'Verbunden seit (Sekunden)'],
    ...clients.map(c => [shownName(c), c.hostname, c.ip, c.mac, c.manufacturer, apName(c.apId), c.band, knownSignal(c), statusLabel(c.status), c.vlanId, c.connectedSince]),
  ];
}

export function deviceTable(devices: Array<{ gateway?: Gateway; ap?: AccessPoint; clients: number }>): Table {
  return [
    ['Name', 'Modell', 'IP-Adresse', 'Status', 'Anbindung', 'Signal der Anbindung (dBm)', 'Clients', 'Betriebszeit', 'OpenWrt-Version'],
    ...devices.map(({ gateway, ap, clients }) => {
      const d = (gateway ?? ap)!;
      return [d.name, d.model, d.ip, statusLabel(d.status), ap ? uplinkLabel(ap) : 'Gateway', ap && uplinkSignal(ap), clients, d.uptime, d.firmwareVersion];
    }),
  ];
}

/** The rows of the "Alarme" tab, in its order. */
export function alertTable(p: Problems, data: TopologyData): Table {
  const ip = new Map<string, string>([data.gateway, ...data.accessPoints, ...data.clients].map(n => [n.id, n.ip]));
  const rule = (level: string) => (a: { nodeId: string; nodeName: string; message: string }): CsvCell[] =>
    [level, a.nodeName, ip.get(a.nodeId), a.message];
  const state = (n: Gateway | AccessPoint): CsvCell[] =>
    [n.status === 'offline' ? 'Kritisch' : 'Warnung', n.name, n.ip, statusLabel(n.status)];
  return [
    ['Stufe', 'Gerät', 'IP-Adresse', 'Meldung'],
    ...p.critical.map(rule('Kritisch')),
    ...p.warning.map(rule('Warnung')),
    ...(p.statusGateway ? [p.statusGateway] : []).map(state),
    ...p.statusAPs.map(state),
    ...p.statusClients.map(c => ['Kritisch', shownName(c), c.ip, statusLabel(c.status)]),
    ...p.hints.map(rule('Hinweis')),
    ...p.hintClients.map(c => ['Hinweis', shownName(c), c.ip, 'Schwaches Signal']),
  ];
}
