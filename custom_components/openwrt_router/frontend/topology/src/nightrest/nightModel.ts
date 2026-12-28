/** nightModel.ts — the words of the Wi-Fi night rest. */

import type { NightData, NightNetwork, NightSettings } from './nightApi';
import type { Tone } from '../simple/simpleModel';

export const DAYS: ReadonlyArray<readonly [string, string]> = [
  ['Mo', 'Montag'], ['Di', 'Dienstag'], ['Mi', 'Mittwoch'], ['Do', 'Donnerstag'],
  ['Fr', 'Freitag'], ['Sa', 'Samstag'], ['So', 'Sonntag'],
];

export interface NightHead { tone: Tone; title: string; sub: string }

/** One sentence for the state; null while the night rest is off and nothing is open. */
export function nightHead(d: NightData): NightHead | null {
  const names = d.networks.filter(n => n.selected).map(n => n.ssid).join(', ');
  const late = d.waking.filter(w => w.late);
  if (late.length > 0) {
    return {
      tone: 'warn',
      title: 'Ein WLAN sollte wieder an sein und ist noch aus',
      sub: `${late.map(w => `${w.ssid} (${w.router})`).join(', ')}. Prüfe, ob der Router Strom hat und erreichbar ist. Home Assistant versucht es weiter.`,
    };
  }
  if (d.waking.length > 0) return { tone: 'ok', title: 'WLANs werden wieder eingeschaltet', sub: 'Das dauert meist ein bis zwei Minuten.' };
  if (d.state === 'off') return null;
  if (d.skipped) return { tone: 'ok', title: 'Diese Nacht bleibt das WLAN an', sub: `Die nächste Nachtruhe gilt wieder: ${names}` };
  if (d.state === 'resting') return { tone: 'ok', title: `Nachtruhe bis ${d.end} Uhr`, sub: `Gerade ausgeschaltet: ${names}` };
  return { tone: 'ok', title: `Nachtruhe von ${d.start} bis ${d.end} Uhr`, sub: `${names} · ${daysText(d.days)}` };
}

export function daysText(days: number[]): string {
  if (days.length === 7) return 'jede Nacht';
  return days.map(d => DAYS[d][0]).join(', ');
}

/** The settings the form starts with: the stored ones, else the guest networks. */
export function startSettings(d: NightData): NightSettings {
  const chosen = d.networks.filter(n => n.selected).map(n => n.ssid);
  const guests = d.networks.filter(n => n.guest && !n.blocked).map(n => n.ssid);
  return {
    enabled: true, start: d.start, end: d.end, days: [...d.days],
    networks: chosen.length > 0 || d.enabled ? chosen : guests,
  };
}

export function blockedText(n: NightNetwork): string | null {
  switch (n.blocked) {
    case 'uplink': return 'Bleibt immer an: Darüber ist ein Router mit deinem Netz verbunden.';
    case 'router': return 'Bleibt immer an: Einer deiner Router ist damit verbunden.';
    case 'home_assistant': return 'Bleibt immer an: Home Assistant selbst ist damit verbunden.';
    default: return null;
  }
}

/** What stops working at night in this network; empty = nothing special. */
export function nightWarnings(n: NightNetwork): string[] {
  const out: string[] = [];
  const found = n.night_devices ?? [];
  if (found.length > 0) {
    const names = found.slice(0, 5).map(d => d.name).join(', ');
    const rest = found.length - 5;
    out.push(rest > 0
      ? `Nachts offline wären: ${names} und ${rest} weitere. Kameras, Melder und andere Smart-Home-Geräte arbeiten dann nicht.`
      : `Nachts offline wären: ${names}. Kameras, Melder und andere Smart-Home-Geräte arbeiten dann nicht.`);
  }
  if (n.own_device) out.push('Dein Gerät nutzt gerade dieses WLAN. Nachts kommst du damit nicht an Home Assistant.');
  return out;
}

export function needsConfirm(d: NightData, s: NightSettings): boolean {
  return d.networks.some(n => s.networks.includes(n.ssid) && nightWarnings(n).length > 0);
}

/** Why the settings cannot be saved yet; null = fine. */
export function problemOf(s: NightSettings): string | null {
  if (s.networks.length === 0) return 'Wähle mindestens ein WLAN.';
  if (s.days.length === 0) return 'Wähle mindestens einen Tag.';
  if (!s.start || !s.end) return 'Trage beide Uhrzeiten ein.';
  if (s.start === s.end) return 'Anfang und Ende müssen verschieden sein.';
  return null;
}
