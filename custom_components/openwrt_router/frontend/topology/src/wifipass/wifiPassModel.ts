/** wifiPassModel.ts — wording and rules of the Wi-Fi password change (no React). */

import { TopologyFetchError } from '../api';
import { plainErrorText } from '../brand/plainError';
import { countLabel } from '../utils/format';
import type { PasswordRun, RunDevice, RunPhase, RunRouter, Same } from './wifiPassApi';

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

/** What the router takes: 8 to 63 characters, no umlauts. null = fine. */
export function passwordProblem(password: string): string | null {
  if (/[^\x20-\x7e]/.test(password)) return 'Umlaute und andere Sonderzeichen wie ß oder € kann nicht jedes Gerät. Nimm Buchstaben von A bis Z, Ziffern und Zeichen wie - oder !.';
  if (password.length < 8) return 'Das Passwort braucht mindestens 8 Zeichen.';
  if (password.length > 63) return 'Das Passwort darf höchstens 63 Zeichen haben.';
  if (password !== password.trim()) return 'Am Anfang oder Ende steht ein Leerzeichen. Das übersieht man leicht beim Eintippen.';
  return null;
}

/** The hint while typing; null = a new password. */
export function sameText(same: Same | null): string | null {
  if (same === 'all') return 'Das ist schon dein jetziges Passwort. Nimm ein anderes.';
  if (same === 'some') return 'Dieses Passwort gilt schon, aber nicht sicher auf jedem Router. Soll es überall gelten, mach einfach weiter.';
  return null;
}

// Without letters and digits that look alike (l, 1, o, 0).
const LETTERS = 'abcdefghijkmnpqrstuvwxyz23456789';

/** Easy to type on a phone: four groups of five, about 100 bits. */
export function suggestPassword(random: (bytes: Uint8Array) => Uint8Array = b => crypto.getRandomValues(b)): string {
  const bytes = random(new Uint8Array(20));
  const text = [...bytes].map(b => LETTERS[b % LETTERS.length]).join('');
  return text.match(/.{5}/g)!.join('-');
}

const escape = (text: string) => text.replace(/[\\;,:"]/g, c => `\\${c}`);

/** The text phones read from a QR code. */
export function wifiQrText(ssid: string, password: string): string {
  return `WIFI:T:WPA;S:${escape(ssid)};P:${escape(password)};;`;
}

export const PHASES: { id: RunPhase; text: string }[] = [
  { id: 'checking', text: 'Alle Router prüfen' },
  { id: 'preparing', text: 'Rückweg auf jedem Router vorbereiten' },
  { id: 'applying', text: 'Neues Passwort auf allen Routern einstellen' },
  { id: 'verifying', text: 'Nachsehen, ob alle Router damit senden' },
  { id: 'saving', text: 'Dauerhaft speichern' },
];

export function runHead(run: PasswordRun): { tone: Tone; text: string } {
  const saved = run.routers.filter(r => r.state === 'saved').length;
  switch (run.state) {
    case 'running':
      return run.phase === 'going_back'
        ? { tone: 'warn', text: 'Es hat nicht überall geklappt. Die Router gehen zum alten Passwort zurück.' }
        : { tone: 'warn', text: `Das Passwort von „${run.ssid}“ wird geändert.` };
    case 'done':
      return { tone: 'ok', text: saved === 1 ? `Das neue Passwort von „${run.ssid}“ gilt.` : `Das neue Passwort von „${run.ssid}“ gilt auf ${saved} Routern.` };
    case 'failed':
      return { tone: 'warn', text: 'Nichts geändert. Das alte Passwort gilt weiter.' };
    case 'reverted':
      return { tone: 'warn', text: 'Es hat nicht überall geklappt. Auf allen Routern gilt wieder das alte Passwort.' };
    case 'interrupted':
      return { tone: 'warn', text: 'Home Assistant wurde dabei neu gestartet. Es gilt wieder das alte Passwort.' };
    default:
      return { tone: 'bad', text: 'Noch nicht alle Router haben sicher das neue Passwort. Ändere es noch einmal, mit demselben neuen Passwort.' };
  }
}

const REASON: Record<string, string> = {
  // the whole change
  router_check: 'Unten steht, welcher Router nicht mitmacht.',
  not_confirmed: 'Nicht jeder Router hat rechtzeitig bestätigt, dass alles läuft.',
  not_saved: 'Ein Router war beim Speichern nicht mehr zu erreichen.',
  same_password: 'Dieses Passwort haben alle Router schon.',
  not_found: 'Kein Router kennt dieses WLAN gerade.',
  repair_running: 'Die Selbstheilung arbeitet gerade an einem Router. Versuche es in ein paar Minuten noch einmal.',
  internal: 'Ein unerwarteter Fehler. Einzelheiten stehen im Log von Home Assistant.',
  // one router
  no_answer: 'Antwortet nicht.',
  not_loaded: 'Ist in Home Assistant gerade nicht verbunden.',
  login_refused: 'Lässt Home Assistant nicht per SSH anmelden. Das ist zum Speichern nötig.',
  not_root: 'Home Assistant ist dort nicht als „root“ angemeldet. Das ist zum Speichern nötig.',
  no_tools: 'Ist kein OpenWrt, wie es hier erwartet wird.',
  unsaved_changes: 'Dort liegen WLAN-Änderungen, die noch nicht gespeichert sind. Speichere oder verwirf sie zuerst.',
  config_changed: 'Die WLAN-Einstellungen haben sich gerade geändert. Versuche es noch einmal.',
  wifi_starting: 'Dort startet ein WLAN gerade oder sendet nicht. Warte eine Minute und versuche es noch einmal. Bleibt es so, schalte dieses WLAN aus und wieder ein.',
  wifi_unclear: 'Sagt gerade nicht vollständig, welche WLANs dort senden. Geändert wurde nichts. Versuche es in einer Minute noch einmal. Bleibt es so, sieh in LuCI unter „Netzwerk“, „WLAN“ nach.',
  not_written: 'Der Speicher des Routers ist voll.',
  revert_failed: 'Das alte Passwort ließ sich nicht zurückholen. Sieh in LuCI unter „Netzwerk“, „WLAN“ nach.',
  link: 'Ein Router ist über dieses WLAN mit einem anderen verbunden. Die Verbindung würde abreißen, deshalb geht es hier nicht.',
  no_password: 'Dieses WLAN hat gar kein Passwort.',
  special_security: 'Dieses WLAN hat mehrere Passwörter oder eine besondere Verschlüsselung. Ändere es in LuCI.',
};

export function reasonText(code: string | null): string {
  return code === null ? '' : REASON[code] ?? 'Das hat nicht geklappt.';
}

export function routerState(router: RunRouter): { tone: Tone; text: string } {
  switch (router.state) {
    case 'waiting': return { tone: 'unknown', text: 'Wird geprüft' };
    case 'ready': return { tone: 'unknown', text: 'Bereit' };
    case 'changed': return { tone: 'warn', text: router.reason ? reasonText(router.reason) : 'Umgestellt, noch nicht gespeichert' };
    case 'saved': return { tone: 'ok', text: 'Neues Passwort' };
    case 'old': return { tone: 'warn', text: 'Altes Passwort' };
    case 'without': return { tone: 'unknown', text: 'Hat dieses WLAN nicht' };
    case 'skipped': return { tone: 'warn', text: 'Ausgelassen, hat noch das alte Passwort' };
    case 'unclear': return { tone: 'bad', text: `Unklar. ${reasonText(router.reason)}`.trim() };
    default: return { tone: 'bad', text: reasonText(router.reason) || 'Das hat nicht geklappt.' };
  }
}

/** Routers that did not answer: only these may be left out. */
export function skippable(run: PasswordRun): RunRouter[] {
  if (run.state !== 'failed' || run.reason !== 'router_check') return [];
  const bad = run.routers.filter(r => r.state === 'error');
  const silent = bad.filter(r => r.reason === 'no_answer' || r.reason === 'not_loaded');
  return bad.length === silent.length && silent.length < run.routers.length ? silent : [];
}

export function missing(run: PasswordRun): RunDevice[] {
  return run.devices.filter(d => !d.back);
}

export function devicesHead(run: PasswordRun): string {
  const open = missing(run).length;
  if (run.devices.length === 0) return 'Beim Ändern war kein Gerät mit diesem WLAN verbunden.';
  if (open === 0) return run.devices.length === 1 ? 'Das Gerät von vorher ist wieder da.' : `Alle ${run.devices.length} Geräte von vorher sind wieder da.`;
  return `${countLabel(open, 'Gerät fehlt', 'Geräte fehlen')} noch, ${run.devices.length - open} von ${run.devices.length} sind wieder da.`;
}

const REFUSED: Record<string, string> = {
  not_released: 'Diese Funktion ist noch nicht freigegeben.',
  busy: 'Es läuft schon eine Änderung.',
  others_at_work: 'Gerade läuft ein Router-Update oder die automatische Kanalwahl. Versuche es danach noch einmal.',
  unreachable: 'Gerade antwortet kein Router.',
  no_password: REASON.no_password,
  special_security: 'Dieses WLAN hat mehrere Passwörter oder eine besondere Verschlüsselung. Sieh in LuCI nach.',
  bad_password: 'Dieses Passwort nehmen die Router nicht an.',
  not_found: 'Kein Router kennt dieses WLAN gerade.',
};

export function errorText(err: unknown): string {
  const known = err instanceof TopologyFetchError && err.code ? REFUSED[err.code] : undefined;
  return known ?? plainErrorText(err);
}
