/** newModel.ts — words and rules for new devices, without React. */

import type { Tone } from '../simple/simpleModel';
import type { NewDevice, NewDevices } from './newApi';

/** What was tapped in a message on the phone: `?new=<id>&do=guest`. */
export interface NewFocus { id: string; step: Step | null }

export type Step = 'allow' | 'guest' | 'block';

/** Reads the address of the panel; null when no message was tapped. */
export function focusOf(search: string): NewFocus | null {
  const params = new URLSearchParams(search);
  const id = params.get('new');
  if (!id) return null;
  const step = params.get('do');
  return { id, step: step === 'guest' || step === 'block' ? step : null };
}

export function deviceName(d: NewDevice): string {
  if (d.name) return d.name;
  if (d.private) return 'Gerät ohne Namen, vermutlich ein Handy';
  return d.vendor ? `Gerät von ${d.vendor}` : 'Gerät ohne Namen';
}

export function placeText(d: NewDevice): string {
  const how = d.link === 'cable' ? 'Kabel' : 'WLAN';
  return d.router ? `${how} · ${d.router}` : how;
}

export function whenText(ts: number, now: Date = new Date()): string {
  const at = new Date(ts * 1000);
  const time = at.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return at.toDateString() === now.toDateString()
    ? `heute ${time}`
    : `${at.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}, ${time}`;
}

export const openDevices = (data: NewDevices): NewDevice[] => data.devices.filter(d => d.state === 'open');
export const decidedDevices = (data: NewDevices): NewDevice[] => data.devices.filter(d => d.state !== 'open');

/** One sentence for the head of the card; null while it is off and empty. */
export function newHead(data: NewDevices): { tone: Tone; title: string; sub: string } | null {
  const open = openDevices(data);
  const strangers = open.filter(d => d.guess === null);
  if (strangers.length > 0) {
    return {
      tone: 'warn',
      title: strangers.length === 1 ? '1 neues Gerät: Kennst du es?' : `${strangers.length} neue Geräte: Kennst du sie?`,
      sub: strangers.slice(0, 3).map(deviceName).join(', '),
    };
  }
  const back = data.devices.filter(d => d.state === 'blocked' && d.here && d.internet_off !== true);
  if (back.length > 0) {
    return {
      tone: 'warn',
      title: back.length === 1 ? 'Ein nicht erlaubtes Gerät ist im Netz' : `${back.length} nicht erlaubte Geräte sind im Netz`,
      sub: back.slice(0, 3).map(deviceName).join(', '),
    };
  }
  if (!data.enabled) return null;
  if (open.length > 0) {
    // A guess by the name: the same name is no proof that it is the same device.
    return {
      tone: 'unknown',
      title: open.length === 1 ? 'Möglicherweise ein bekanntes Gerät: bitte prüfen' : `${open.length} Geräte sind möglicherweise bekannt: bitte prüfen`,
      sub: 'Der Name passt zu einem bekannten Gerät. Das ist eine Vermutung, kein Beweis.',
    };
  }
  return { tone: 'ok', title: 'Kein unbekanntes Gerät', sub: 'Kommt ein neues dazu, wirst du gefragt.' };
}

/** The refusing answer: without the Internet pause it only takes a note. */
export const blockLabel = (canBlock: boolean): string => (canBlock ? 'Sperren' : 'Nur vermerken');

/** What was decided, and what is true about it right now. */
export function stateText(d: NewDevice): string {
  switch (d.state) {
    case 'allowed': return 'Erlaubt';
    // Showing the QR code moves no device: only what the routers see is said.
    case 'guest': return d.here ? 'Soll ins Gäste-WLAN, ist aber noch im Heimnetz' : 'Soll ins Gäste-WLAN. Im Heimnetz gerade nicht zu sehen, der Wechsel ist nicht geprüft';
    case 'blocked':
      // "Gesperrt" only with the router's word; the pause cuts the Internet, not the home network.
      if (d.internet_off === true) return d.here ? 'Internet gesperrt, vom Router bestätigt. Im Heimnetz ist es weiter erreichbar' : 'Internet gesperrt, vom Router bestätigt';
      if (d.internet_off === null) return 'Sperre angefordert, Bestätigung des Routers fehlt';
      return d.here ? 'Nur vermerkt, nicht gesperrt: noch im Heimnetz' : 'Nur vermerkt, nicht gesperrt: gerade nicht zu sehen';
    default: return 'Noch nicht entschieden';
  }
}
