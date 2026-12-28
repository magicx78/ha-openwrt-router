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
    return { tone: 'ok', title: 'Kein fremdes Gerät', sub: 'Unten steht ein bekanntes Gerät, das wahrscheinlich nur seine Adresse gewechselt hat.' };
  }
  return { tone: 'ok', title: 'Kein unbekanntes Gerät', sub: 'Kommt ein neues dazu, wirst du gefragt.' };
}

/** What was decided, and what is true about it right now. */
export function stateText(d: NewDevice): string {
  switch (d.state) {
    case 'allowed': return 'Erlaubt';
    case 'guest': return d.here ? 'Soll ins Gäste-WLAN, ist aber noch im Heimnetz' : 'Soll ins Gäste-WLAN, im Heimnetz gerade nicht zu sehen';
    case 'blocked':
      if (d.internet_off === true) return d.here ? 'Gesperrt: kein Internet, im Heimnetz noch zu sehen' : 'Gesperrt: kein Internet';
      if (d.internet_off === null) return 'Gesperrt, der Router hat es aber noch nicht bestätigt';
      return d.here ? 'Nicht erlaubt, aber noch im Heimnetz' : 'Nicht erlaubt, gerade nicht zu sehen';
    default: return 'Noch nicht entschieden';
  }
}
