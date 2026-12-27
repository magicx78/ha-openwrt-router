/** recordModel.ts — words and rules for the device records, without React. */

import type { DeviceCategory } from '../types';
import { clientDisplayName, clientVendor } from '../utils/clientName';
import type { DeviceRecord, KnownDevice, RecordInput, WakeAnswer } from './recordApi';

export const LIMITS = { name: 64, owner: 64, note: 500 } as const;

/** Kinds of the backend (device_records.KINDS) in the order of the list. */
export const KINDS: ReadonlyArray<readonly [string, string, DeviceCategory]> = [
  ['phone', 'Handy', 'smartphone'],
  ['tablet', 'Tablet', 'smartphone'],
  ['computer', 'Computer', 'laptop'],
  ['tv', 'Fernseher', 'other'],
  ['speaker', 'Lautsprecher', 'iot'],
  ['console', 'Spielkonsole', 'other'],
  ['printer', 'Drucker', 'other'],
  ['camera', 'Kamera', 'iot'],
  ['smart_home', 'Smart-Home-Gerät', 'iot'],
  ['server', 'Server oder Netzwerkspeicher', 'other'],
  ['network', 'Netzwerkgerät', 'other'],
  ['other', 'Anderes Gerät', 'other'],
];

const kindOf = (kind: string | null | undefined) => KINDS.find(k => k[0] === kind);

export const kindLabel = (kind: string | null | undefined): string | undefined => kindOf(kind)?.[1];

/** The icon for a chosen kind; undefined = guess it as before. */
export const kindCategory = (kind: string | null | undefined): DeviceCategory | undefined => kindOf(kind)?.[2];

/** What is entered, as label and value; nothing for what is not. */
export function recordFacts(record: DeviceRecord | null | undefined): Array<[string, string]> {
  const facts: Array<[string, string | null | undefined]> = [
    ['Art', kindLabel(record?.kind)], ['Besitzer', record?.owner], ['Notiz', record?.note],
  ];
  return facts.filter((f): f is [string, string] => !!f[1]);
}

/** Text a search looks through. */
export const recordText = (record: DeviceRecord | null | undefined): string =>
  recordFacts(record).map(f => f[1]).join('\n');

export const inputOf = (record: DeviceRecord | null | undefined): RecordInput => ({
  name: record?.name ?? '', kind: record?.kind ?? '', owner: record?.owner ?? '', note: record?.note ?? '',
});

const vendorOf = (d: KnownDevice) =>
  clientVendor({ mac: d.mac, randomMac: d.random_mac, haManufacturer: d.manufacturer ?? undefined, serverVendor: d.vendor ?? undefined });

export const knownManufacturer = (d: KnownDevice): string | undefined => vendorOf(d).manufacturer;

export const knownName = (d: KnownDevice): string => clientDisplayName({
  mac: d.mac, haName: d.ha_name ?? undefined, hostname: d.hostname ?? undefined,
  manufacturer: knownManufacturer(d), randomMac: d.random_mac,
});

export const linkText = (d: KnownDevice): string =>
  d.link === null ? 'gerade nicht gesehen' : [d.link === 'wifi' ? 'WLAN' : 'Kabel', d.router].filter(Boolean).join(' · ');

/** Devices that match, those that are there first, then by name. */
export function findKnown(devices: KnownDevice[], query: string, hidden: ReadonlySet<string> = new Set()): KnownDevice[] {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  // A MAC may be typed with ":", "-", "." or nothing between.
  const hex = query.replace(/[\s:.-]/g, '').toLowerCase();
  const macHit = (d: KnownDevice) => /^[0-9a-f]{4,}$/.test(hex) && d.mac.replace(/:/g, '').toLowerCase().includes(hex);
  return devices
    .filter(d => !hidden.has(d.mac.toLowerCase()))
    .map(d => ({ d, name: knownName(d) }))
    .filter(({ d, name }) => {
      const text = [name, d.hostname, d.ip, d.mac, knownManufacturer(d), recordText(d.record)].join('\n').toLowerCase();
      return macHit(d) || words.every(w => text.includes(w));
    })
    .sort((a, b) => Number(a.d.link === null) - Number(b.d.link === null) || a.name.localeCompare(b.name, 'de'))
    .map(x => x.d);
}

/** Only a device with a fixed address that is not on Wi-Fi right now. */
export const canWake = (d: KnownDevice): boolean => d.link !== 'wifi' && !d.random_mac;

export const wakeText = ({ near }: WakeAnswer): string => near === false
  ? 'Gesendet, kommt aber wahrscheinlich nicht an: Das Gerät liegt in einem anderen Netz als Home Assistant.'
  : 'Wecksignal gesendet. Der Start dauert oft ein bis zwei Minuten. Bleibt das Gerät aus, ist an ihm das Aufwecken über das Netzwerk (Wake-on-LAN) wahrscheinlich nicht eingeschaltet.';

/**
 * What the form says about the trust state of the Security Center; null: it is
 * off or did not answer. A quarantined device is not offered (the backend
 * refuses it), it belongs into the Security Center.
 */
export function trustLine(trust: string | null | undefined): { text: string; offer: boolean } | null {
  switch (trust) {
    case 'known': return { text: 'Du hast dieses Gerät als bekannt bestätigt.', offer: false };
    case 'quarantined': return { text: 'Dieses Gerät ist im Security Center unter Quarantäne.', offer: false };
    case 'suspicious': return { text: 'Das Security Center hat hier mehrere Auffälligkeiten gesehen. Bestätige es nur, wenn du sicher bist.', offer: true };
    case 'new':
    case 'unrecognized': return { text: 'Dann meldet das Security Center es nicht mehr als neu oder unbekannt.', offer: true };
    default: return null;
  }
}
