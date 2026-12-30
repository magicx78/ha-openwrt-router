/** replaceModel.ts — wording and rules of replacing a router (no React). */

import { TopologyFetchError } from '../api';
import { plainErrorText } from '../brand/plainError';
import type { PlanItem, PortRow, ReplacePhase, ReplaceRouter, ReplaceRun, ReplaceState } from './replaceApi';

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

export const day = (iso: string) => new Date(iso).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });

/** Is this router prepared for the day it breaks? */
export function backupText(router: ReplaceRouter): { tone: Tone; text: string } {
  switch (router.backup) {
    case 'ready': return { tone: 'ok', text: router.backup_at ? `Vorbereitet, Sicherung vom ${day(router.backup_at)}` : 'Vorbereitet' };
    case 'locked': return { tone: 'warn', text: 'Die Sicherung ist verschlossen. Öffne sie zuerst mit deinem Passwort im Configuration Manager.' };
    case 'no_archive': return { tone: 'warn', text: 'Die Sicherung ist nicht vollständig. Für den Ersatz fehlt das Archiv.' };
    default: return { tone: 'warn', text: 'Noch keine Sicherung. Mache eine unter „Router-Sicherungen“.' };
  }
}

/** The line on the closed card. A router without a backup is no alarm here: the backup card says it. */
export function overview(state: ReplaceState): { tone: Tone; text: string } {
  const ready = state.routers.filter(r => r.backup === 'ready');
  const gone = ready.filter(r => !r.online);
  if (gone.length > 0) return { tone: 'unknown', text: `${gone[0].title} antwortet nicht. Ist er kaputt, kannst du ihn hier ersetzen.` };
  if (ready.length === state.routers.length) return { tone: 'ok', text: ready.length === 1 ? 'Dein Router ist vorbereitet.' : 'Alle Router sind vorbereitet.' };
  return { tone: 'unknown', text: `${ready.length} von ${state.routers.length} Routern sind vorbereitet.` };
}

const list = (names: string[]) => names.join(', ');

/** One finding of the preview as a sentence. */
export function itemText(item: PlanItem): string {
  const names = list(item.names);
  switch (item.code) {
    case 'name': return `Name: ${names}`;
    case 'networks': return `Netze: ${names}`;
    case 'wifi': return `WLANs mit ihren Passwörtern: ${names}`;
    case 'address': return `Adresse im Heimnetz: ${names}`;
    case 'dhcp': return 'Adressen an deine Geräte verteilen';
    case 'fixed_addresses': return `Feste Adressen für: ${names}`;
    case 'firewall': return 'Regeln der Firewall';
    case 'port_forwards': return `Portfreigaben: ${names}`;
    case 'extra': return `Einstellungen von: ${names}`;
    case 'address_by_dhcp': return 'Der alte Router bekam seine Adresse vom Hauptrouter. Der neue bekommt dort eine andere. Hatte der alte eine feste, trage sie im Hauptrouter für den neuen ein.';
    case 'fewer_sockets': return 'Der neue Router hat weniger LAN-Buchsen. Für einige Kabel brauchst du vielleicht einen kleinen Switch.';
    case 'replaced_wifi': return `Diese WLANs auf dem neuen Router fallen weg: ${names}`;
    case 'package': return `Auf dem neuen Router fehlen Programme. Installiere sie, bevor du umstellst, sonst fehlt danach, was sie tun: ${names}`;
    case 'other_configs': return `Einstellungen von Zusatzprogrammen. Richte sie bei Bedarf neu ein: ${names}`;
    case 'access': return 'Zugang zum Router (Anmeldung, SSH, Webseite). Hier gilt, was auf dem neuen Router eingestellt ist.';
    case 'ssh_keys': return 'Eigene SSH-Schlüssel. Trage sie in LuCI unter „System“, „Administration“ ein.';
    case 'cron': return 'Geplante Aufgaben (Cron). Sie stehen in LuCI unter „System“, „Geplante Aufgaben“.';
    case 'socket_missing': return `Für diese Buchsen ist keine frei. Ihr Netz hängt danach an keinem Kabel: ${names}`;
    case 'wifi_only': return `Diese Netze gibt es danach nur per WLAN. Ihre Buchsen stellst du in LuCI ein: ${names}`;
    case 'device_missing': return `Diese Netzwerkkarten gibt es auf dem neuen Router nicht: ${names}`;
    case 'network_no_socket': return `Diese Netze haben danach keine Buchse: ${names}`;
    case 'dsl_modem': return 'Das DSL-Modem. Der alte Router war selbst mit der Telefondose verbunden, das ist je Modell anders. Den Anschluss richtest du von Hand ein.';
    case 'old_switch': return 'Die Aufteilung der Buchsen. Der alte Router beschreibt sie auf eine Art, die es heute nicht mehr gibt.';
    case 'provider_vlan': return `Die Nummer deines Internetanbieters (VLAN ${names}). Trage sie in LuCI unter „Netzwerk“, „Switch“ ein.`;
    case 'band_missing': return `Der neue Router kann nicht alle Funkbänder: ${list(item.names.map(bandText))}`;
    case 'wifi_missing': return `Diese WLANs entfallen, weil ihr Funkband fehlt: ${names}`;
    case 'no_radio': return 'WLAN. Der neue Router hat keines.';
    case 'roaming_keys': return `Schneller Wechsel zwischen Routern (802.11r) mit fest eingetragenen Nachbarn. Trage den neuen Router bei den anderen nach: ${names}`;
    case 'dns_files': return 'Eigene Dateien der Namensauflösung (DNS)';
    case 'firewall_files': return 'Eigene Dateien der Firewall';
    case 'hardware_offload': return 'Die Beschleunigung in Hardware. Schalte sie in LuCI unter „Netzwerk“, „Firewall“ ein, wenn der neue Router sie kann.';
    default: return names ? `${item.code}: ${names}` : item.code;
  }
}

const bandText = (band: string) => ({ '2g': '2,4 GHz', '5g': '5 GHz', '6g': '6 GHz', '60g': '60 GHz' })[band] ?? band;

export const JOB: Record<PortRow['job'], string> = { lan: 'Heimnetz', wan: 'Internet', vlan: 'Eigenes Netz' };

/** Two jobs cannot share one socket. */
export function doubled(ports: PortRow[]): string[] {
  const used = ports.map(p => p.new).filter((p): p is string => p !== null);
  return [...new Set(used.filter((p, i) => used.indexOf(p) !== i))];
}

export const PHASES: { id: ReplacePhase; text: string }[] = [
  { id: 'checking', text: 'Beide Router prüfen' },
  { id: 'preparing', text: 'Rückweg auf dem neuen Router vorbereiten' },
  { id: 'restarting', text: 'Aufgaben übertragen und neu starten' },
  { id: 'verifying', text: 'Nachsehen, ob Verbindung und WLAN da sind' },
  { id: 'saving', text: 'Dauerhaft behalten' },
];

export function runHead(run: ReplaceRun): { tone: Tone; text: string } {
  switch (run.state) {
    case 'running':
      return run.phase === 'going_back'
        ? { tone: 'warn', text: 'Der neue Router geht zu seinen früheren Einstellungen zurück.' }
        : { tone: 'warn', text: `Der neue Router übernimmt die Aufgaben von „${run.old_title}“.` };
    case 'done': return { tone: 'ok', text: `Der neue Router arbeitet jetzt als „${run.old_title}“.` };
    case 'failed': return { tone: 'warn', text: 'Der neue Router wurde nicht umgestellt.' };
    case 'reverted': return { tone: 'warn', text: 'Der neue Router hat wieder seine früheren Einstellungen.' };
    case 'interrupted': return { tone: 'warn', text: 'Home Assistant wurde dabei neu gestartet. Der neue Router geht nach etwa sieben Minuten von selbst zurück.' };
    default: return { tone: 'bad', text: 'Der neue Router antwortet nicht.' };
  }
}

export const UNCLEAR_HELP = [
  'Warte zehn Minuten. Hat er die neuen Einstellungen nicht bestätigt bekommen, geht er von selbst zurück.',
  'Zieh dann den Stecker, warte zehn Sekunden und stecke ihn wieder ein.',
  'Antwortet er weiter nicht, setze ihn mit seiner Reset-Taste zurück (etwa zehn Sekunden drücken) und fange von vorn an.',
];

export const WARNING: Record<string, string> = {
  wifi_silent: 'Nicht alle WLANs senden schon. Manche Kanäle brauchen einige Minuten. Bleibt eines stumm, sieh in LuCI unter „Netzwerk“, „WLAN“ nach.',
  ssh_key: 'Für den alten Router war ein SSH-Schlüssel bestätigt. Bestätige den neuen im Configuration Manager, sonst macht er keine Sicherungen.',
  entry_gone: 'Der Eintrag des alten Routers wurde inzwischen aus Home Assistant entfernt.',
};

const REASON: Record<string, string> = {
  // before anything happens
  not_released: 'Das Umstellen ist noch nicht freigegeben.',
  busy: 'Gerade wird schon ein Router ersetzt.',
  finish_first: 'Schließe zuerst den letzten Ersatz ab.',
  others_at_work: 'Gerade läuft ein Router-Update oder eine WLAN-Änderung. Versuche es danach noch einmal.',
  preview_gone: 'Die Vorschau ist zu alt. Sieh sie dir noch einmal an.',
  unknown_router: 'Diesen Router gibt es in Home Assistant nicht mehr.',
  backup_none: 'Von diesem Router gibt es keine Sicherung.',
  backup_no_archive: 'Die Sicherung ist nicht vollständig. Für den Ersatz fehlt das Archiv.',
  backup_locked: 'Die Sicherung ist verschlossen. Öffne sie zuerst im Configuration Manager.',
  backup_damaged: 'Die Sicherung lässt sich nicht lesen.',
  backup_incomplete: 'In der Sicherung fehlen die Netzwerk-Einstellungen.',
  address_by_dhcp: 'Der alte Router bekam seine Adresse vom Hauptrouter. Dafür gibt es keine Startdatei. Schließe den neuen Router an, füge ihn in Home Assistant hinzu und wähle dann „Er steht schon in Home Assistant“.',
  address_tagged: 'Der alte Router war nur über ein besonderes Netz (VLAN) erreichbar. Dafür gibt es keine Startdatei. Füge den neuen Router zuerst in Home Assistant hinzu.',
  old_alive: 'Der alte Router antwortet noch. Zieh zuerst seinen Stecker, sonst gibt es dieselbe Adresse zweimal.',
  already_there: 'Dieser Router hat schon dieselben Einstellungen. Hast du den neuen Router angeschlossen?',
  new_too_old: 'Auf dem neuen Router läuft ein zu altes OpenWrt. Nötig ist mindestens 21.02.',
  bad_ports: 'Diese Wahl der Buchsen geht nicht.',
  not_readable: 'Die Einstellungen ließen sich nicht lesen. Einzelheiten stehen im Log von Home Assistant.',
  // the new router
  no_answer: 'Der neue Router antwortet nicht. Ist er eingeschaltet und mit deinem Netz verbunden? Nach dem Einstecken braucht er zwei bis drei Minuten.',
  login_refused: 'Der neue Router lässt Home Assistant nicht anmelden. Hat er schon ein anderes Passwort, trage es in Home Assistant bei diesem Router ein.',
  no_web: 'Der neue Router antwortet nicht über seine Webseite. Ist dort LuCI installiert?',
  not_root: 'Home Assistant ist dort nicht als „root“ angemeldet. Das ist zum Umstellen nötig.',
  no_tools: 'Das ist kein OpenWrt, wie es hier erwartet wird.',
  unsaved_changes: 'Auf dem neuen Router liegen Änderungen, die noch nicht gespeichert sind. Speichere oder verwirf sie zuerst in LuCI.',
  config_changed: 'Die Einstellungen des neuen Routers haben sich seit der Vorschau geändert. Sieh sie dir noch einmal an.',
  bad_config: 'Der neue Router versteht die Einstellungen nicht. Es wurde nichts geändert.',
  not_written: 'Der Speicher des neuen Routers ist voll.',
  no_password: 'Der neue Router hat kein Passwort, und Home Assistant kennt auch keines für den alten.',
  password_not_set: 'Der neue Router hat das Passwort nicht angenommen.',
  repair_running: 'Die Selbstheilung arbeitet gerade an diesem Router. Versuche es in ein paar Minuten noch einmal.',
  internal: 'Ein unerwarteter Fehler. Einzelheiten stehen im Log von Home Assistant.',
  // after the restart
  not_back: 'Nach dem Neustart kam keine Antwort.',
  not_confirmed: 'Die Bestätigung kam nicht rechtzeitig an.',
  not_saved: 'Die neuen Einstellungen ließen sich nicht bestätigen.',
  nothing_to_undo: 'Es gibt nichts mehr zurückzunehmen.',
};

export const reasonText = (code: string | null): string => (code === null ? '' : REASON[code] ?? 'Das hat nicht geklappt.');

export function errorText(err: unknown): string {
  const known = err instanceof TopologyFetchError && err.code ? REASON[err.code] : undefined;
  return known ?? plainErrorText(err);
}

/** Routers that could be the new one: another one that answers. */
export const candidates = (state: ReplaceState, old: string): ReplaceRouter[] => state.routers.filter(r => r.entry_id !== old && r.online);

export function bytesOf(base64: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(base64), c => c.charCodeAt(0));
}
