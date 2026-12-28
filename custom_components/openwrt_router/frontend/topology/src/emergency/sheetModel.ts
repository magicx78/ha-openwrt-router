/**
 * sheetModel.ts — which devices are on the emergency sheet, and in which order
 * they are plugged in again. Pure functions, tested in sheet.test.mjs.
 */

import type { TopologyData } from '../types';
import type { SheetData, SheetNotes } from './sheetApi';

export interface SheetDevice {
  /** Key of the place: the config entry, which stays the same. */
  key: string;
  name: string;
  model: string;
  ip: string;
  main: boolean;
  /** Name of the device that has to run first; null for the main router. */
  after: string | null;
}

/** Longest entry the backend takes (emergency_sheet.py). */
export const TEXT_MAX = 60;

/**
 * Main router first, then every device after the one it is connected to.
 * Switches only when they are set up here: a guessed one may not exist.
 */
export function sheetDevices(data: TopologyData): SheetDevice[] {
  if (data.noRouters) return [];
  const gw = data.gateway;
  const switches = data.switchNodes.filter(s => s.managed);
  const known = new Set(switches.map(s => s.id));
  const rest = [
    ...switches.map(s => ({ id: s.id, parent: gw.id, key: s.entryId ?? s.id, name: s.label, model: s.model ?? '', ip: s.host ?? '' })),
    ...data.accessPoints.map(a => ({
      // behind a guessed switch: in truth behind the main router
      id: a.id, parent: a.uplinkTo, key: a.entryId ?? a.id, name: a.name, model: a.model, ip: a.ip,
    })),
  ];
  for (const a of data.accessPoints) known.add(a.id);
  const out: SheetDevice[] = [{ key: gw.entryId ?? gw.id, name: gw.name, model: gw.model, ip: gw.ip, main: true, after: null }];
  const names = new Map([[gw.id, gw.name]]);
  let level = [gw.id];
  let open = rest.map(r => (known.has(r.parent) && r.parent !== r.id ? r : { ...r, parent: gw.id }));
  while (open.length) {
    let next = open.filter(r => level.includes(r.parent));
    // a loop in the data: list the devices after the main router instead of losing them
    if (!next.length) next = open.map(r => ({ ...r, parent: gw.id }));
    next.sort((a, b) => level.indexOf(a.parent) - level.indexOf(b.parent) || a.name.localeCompare(b.name));
    for (const r of next) {
      out.push({ key: r.key, name: r.name, model: r.model, ip: r.ip, main: false, after: names.get(r.parent) ?? gw.name });
      names.set(r.id, r.name);
    }
    const done = new Set(next.map(r => r.id));
    open = open.filter(r => !done.has(r.id));
    level = next.map(r => r.id);
  }
  return out;
}

/** Entered place, else the room in Home Assistant, else '' (a blank on the paper). */
export function placeOf(device: SheetDevice, data: SheetData): string {
  return data.notes.places[device.key] || data.areas[device.key] || '';
}

/** What is still blank on the paper, as one sentence; '' when nothing is. */
export function missingText(devices: SheetDevice[], data: SheetData): string {
  const n: SheetNotes = data.notes;
  const places = devices.filter(d => !placeOf(d, data)).length;
  const parts = [
    places === 1 ? 'Ort von 1 Gerät' : places > 1 ? `Ort von ${places} Geräten` : '',
    !n.no_modem && !n.modem_place ? 'Ort des Modems' : '',
    n.provider_phone ? '' : 'Telefon des Anbieters',
    n.helper_phone ? '' : 'jemand, der helfen kann',
  ].filter(Boolean);
  return parts.length ? `Noch leer: ${parts.join(', ')}.` : '';
}
