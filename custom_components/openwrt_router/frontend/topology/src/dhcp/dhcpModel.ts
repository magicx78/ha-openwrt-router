/** dhcpModel.ts — wording and small rules of the DHCP pages (no React, no DOM). */

import { TopologyFetchError } from '../api';
import { countLabel } from '../utils/format';
import type { Tone as SimpleTone } from '../simple/simpleModel';
import type { DhcpChange, DhcpDevice, DhcpNet, DhcpNetwork, DhcpRun, DhcpState, Finding, Line, RunPhase, Warning } from './dhcpApi';

// ── Names ───────────────────────────────────────────────────────────────────

export function deviceName(d: Pick<DhcpDevice, 'name' | 'manufacturer'>): string {
  return d.name ?? (d.manufacturer ? `Gerät von ${d.manufacturer}` : 'Gerät ohne Namen');
}

/** "Heimnetz" says more than "lan"; every other name stays as the router has it. */
export function networkName(n: { interface: string }): string {
  if (n.interface === 'lan') return 'Heimnetz';
  if (/^(guest|gast)/i.test(n.interface)) return 'Gäste-Netz';
  return `Netz „${n.interface}“`;
}

export function findDevice(state: DhcpState, mac: unknown): DhcpDevice | undefined {
  const key = String(mac).toUpperCase();
  return state.networks.flatMap(n => n.devices).find(d => d.mac === key);
}

const nameOf = (state: DhcpState, mac: unknown): string => {
  const found = findDevice(state, mac);
  return found ? deviceName(found) : 'Gerät ohne Namen';
};

const addressNumber = (ip: string | null): number => (ip ?? '').split('.').reduce((n, part) => n * 256 + Number(part), 0);

/** For people: known names first, by the alphabet. Our routers are no devices. */
export function byName(devices: DhcpDevice[]): DhcpDevice[] {
  return devices
    .filter(d => d.kind !== 'router')
    .sort((a, b) => Number(!a.name) - Number(!b.name) || deviceName(a).localeCompare(deviceName(b), 'de') || addressNumber(a.ip) - addressNumber(b.ip));
}

// ── State of one device ───────────────────────────────────────────────────────

export function addressLine(d: DhcpDevice): string {
  if (d.kind === 'router') return 'Einer deiner Router';
  if (d.reserved && d.ip && d.reserved !== d.ip) return `Bekommt ${d.reserved}, sobald es sich neu verbindet`;
  if (d.reserved) return d.ip ? 'Bekommt immer diese Adresse' : 'Gerade nicht da, die Adresse bleibt frei für dieses Gerät';
  if (d.kind === 'self') return 'Adresse kommt nicht vom Router, sie steht wohl im Gerät selbst';
  if (d.kind === 'unsure') return 'Noch unklar: Der Router wurde neu gestartet, und das Gerät hat sich seitdem nicht bei ihm gemeldet';
  return 'Adresse kann sich ändern';
}

const HOUR = 3600;
const UNIT: Record<string, number> = { s: 1, m: 60, h: HOUR, d: 24 * HOUR, w: 7 * 24 * HOUR };

export function leaseText(value: string): string {
  if (value === 'infinite') return 'unbegrenzt';
  const match = /^(\d+)([smhdw]?)$/.exec(value);
  if (!match) return value;
  const seconds = Number(match[1]) * (UNIT[match[2]] ?? 1);
  if (seconds % (24 * HOUR) === 0) return countLabel(seconds / (24 * HOUR), 'Tag', 'Tage');
  if (seconds % HOUR === 0) return countLabel(seconds / HOUR, 'Stunde', 'Stunden');
  if (seconds % 60 === 0) return countLabel(seconds / 60, 'Minute', 'Minuten');
  return `${seconds} Sekunden`;
}

export const IPV6_MODES: ReadonlyArray<readonly [string, string]> = [
  ['disabled', 'aus'], ['server', 'an'], ['relay', 'weiterreichen'], ['hybrid', 'an oder weiterreichen'],
];

const modeText = (value: string): string => IPV6_MODES.find(([id]) => id === value)?.[1] ?? value;

// ── What a change does ─────────────────────────────────────────────────────────

const WHAT: Record<string, string> = {
  name: 'Name im Netz', hostid: 'IPv6-Endung', range: 'Bereich', lease_time: 'Gültigkeit einer Adresse', dns: 'DNS-Server',
  gateway: 'Gateway', options: 'Weitere Optionen', ra: 'IPv6 im Netz bekannt machen', dhcpv6: 'IPv6-Adressen vergeben',
};

export function lineText([what, before, after]: Line): string {
  if (what === 'server') return after === 'on' ? 'Vergibt ab jetzt Adressen' : 'Vergibt keine Adressen mehr';
  if (what === 'address') {
    if (after === null) return `${before} ist nicht mehr fest zugeordnet`;
    return before === null ? `Bekommt immer ${after}` : `Feste Adresse vorher ${before}, danach ${after}`;
  }
  const show = (value: string | null): string => {
    if (value === null) return what === 'dns' || what === 'gateway' ? 'der Router selbst' : 'nichts';
    if (what === 'lease_time') return leaseText(value);
    return what === 'ra' || what === 'dhcpv6' ? modeText(value) : value;
  };
  const label = WHAT[what] ?? what;
  return before === null && what !== 'dns' && what !== 'gateway'
    ? `${label}: ${show(after)}`
    : `${label}: vorher ${show(before)}, danach ${show(after)}`;
}

export function warningText(w: Warning): string {
  const count = w.count ?? 0;
  switch (w.code) {
    case 'private_mac':
      return 'Das Gerät nutzt eine private Adresse (Privat-MAC). Wechselt es sie, bekommt es wieder irgendeine IP-Adresse. Abhilfe: Im Gerät beim WLAN die private Adresse ausschalten.';
    case 'new_address':
      return `Das Gerät hat gerade ${w.from}. Die neue Adresse ${w.to} bekommt es erst, wenn es sich neu verbindet.`;
    case 'several_devices':
      return `Der Eintrag gilt für ${count} Geräte. Er fällt für alle weg.`;
    case 'devices_move':
      return `Außerhalb des neuen Bereichs: ${countLabel(count, 'Gerät', 'Geräte')}. Dort ändert sich die Adresse nach und nach.`;
    case 'too_small':
      return `Der Bereich ist kleiner als die Zahl der bekannten Geräte (${count}). Dann gehen einige leer aus.`;
    case 'self_in_range':
      return `Im neuen Bereich gibt es Adressen, die nicht vom Router kommen (${count}). Ordne sie fest zu, damit nichts doppelt vergeben wird.`;
    case 'last_server':
      return 'Danach verteilt in diesem Netz niemand mehr Adressen. Neue Geräte kommen nicht ins Netz, nach und nach auch die anderen nicht. Richtig ist das nur, wenn ein anderes Gerät es übernimmt.';
    case 'ipv6_too':
      return 'IPv6-Adressen verteilt der Router in diesem Netz dann auch nicht mehr.';
    default:
      return 'Bitte prüfe die Änderung genau.';
  }
}

const REASONS: Record<string, string> = {
  // the request
  not_released: 'Diese Änderung ist noch nicht freigegeben. Du siehst nur, was sie bewirken würde.',
  switched_off: 'Schalte zuerst „Änderungen erlauben“ ein.',
  busy: 'Gerade läuft schon eine Änderung oder eine Suche. Warte einen Moment.',
  others_at_work: 'Gerade bekommt ein Router ein Update. Versuche es danach noch einmal.',
  needs_confirm: 'Bestätige zuerst, dass danach niemand mehr Adressen verteilt.',
  nothing_to_undo: 'Es gibt nichts mehr zurückzunehmen.',
  // the entries
  bad_mac: 'Das ist keine MAC-Adresse. Sie sieht so aus: 00:11:22:33:44:55.',
  device_unknown: 'Dieses Gerät kennt gerade kein Router. Verbinde es und versuche es dann noch einmal.',
  no_server: 'In diesem Netz verteilt keiner deiner Router Adressen. Ordne die Adresse dort zu, wo sie verteilt werden.',
  two_servers: 'Zwei Router verteilen hier Adressen. Löse zuerst das.',
  bad_address: 'Das ist keine IP-Adresse. Sie sieht so aus: 192.168.1.50.',
  address_unknown: 'Die Adresse dieses Geräts ist nicht bekannt. Gib eine ein.',
  outside_network: 'Diese Adresse gehört nicht zu diesem Netz.',
  router_address: 'Diese Adresse hat schon einer deiner Router.',
  in_ethers: 'Diese Zuordnung steht auf dem Router in der Datei /etc/ethers. Ändere sie dort.',
  address_reserved: 'Diese Adresse ist schon einem anderen Gerät fest zugeordnet.',
  address_in_use: 'Diese Adresse benutzt gerade ein anderes Gerät.',
  bad_name: 'Der Name darf nur Buchstaben von A bis Z, Ziffern und Bindestriche haben.',
  name_taken: 'Diesen Namen hat schon ein anderes Gerät.',
  bad_hostid: 'Die IPv6-Endung besteht aus höchstens 8 Zeichen von 0 bis 9 und a bis f.',
  nothing_to_do: 'Das ist schon so eingestellt.',
  not_found: 'Diesen Eintrag gibt es auf dem Router nicht mehr. Lies die Router neu ein.',
  bad_option: 'Eine Option stimmt nicht. Schreibe je Zeile Nummer, Komma, Wert, zum Beispiel 42,192.168.1.10.',
  needs_static: 'Dieser Router bekommt seine Adresse selbst von einem anderen. Er kann hier keine verteilen.',
  bad_range: 'Anfang und Ende müssen in diesem Netz liegen, der Anfang zuerst.',
  router_in_range: 'Die Adresse des Routers liegt in diesem Bereich. Lass sie aus.',
  bad_lease_time: 'Die Gültigkeit stimmt nicht. Beispiele: 30m, 12h, 7d. Kürzer als 2 Minuten geht nicht.',
  bad_ipv6_mode: 'Diese IPv6-Einstellung gibt es nicht.',
  bad_dns: 'Gib höchstens vier IP-Adressen für DNS an, mit Komma getrennt.',
  bad_gateway: 'Das Gateway ist keine IP-Adresse.',
  other_server: 'In diesem Netz verteilt schon ein anderes Gerät Adressen. Zwei zugleich stören sich.',
  bad_request: 'Diese Änderung kennt der Router nicht.',
  needs_ssh: 'Zum Ändern braucht dieser Router den SSH-Zugang. Er steht in Home Assistant in den Einstellungen des Routers.',
  unsaved_changes: 'Auf dem Router warten noch ungespeicherte Änderungen, zum Beispiel aus LuCI. Speichere oder verwirf sie dort zuerst.',
  special_setup: 'Auf diesem Router verteilt ein anderer Dienst (odhcpd) die Adressen. Das kann diese Seite nur anzeigen.',
  changed_since: 'Der Eintrag wurde inzwischen anders geändert. Er bleibt, wie er ist.',
  // the run
  config_changed: 'Die Einstellungen auf dem Router haben sich inzwischen geändert. Sieh dir die Änderung noch einmal an.',
  no_answer: 'Der Router hat nicht geantwortet.',
  login_refused: 'Der Router hat die Anmeldung abgelehnt.',
  service_failed: 'Der Dienst für die Adressen kam mit den neuen Werten nicht hoch.',
  not_confirmed: 'Der Router hat nicht rechtzeitig gemeldet, dass alles läuft.',
  not_serving: 'Der Router hat die neuen Werte nicht so übernommen wie gewünscht.',
  no_address: 'Bei der Probe hat ein anderer Router keine passende Adresse bekommen.',
  not_saved: 'Die neuen Werte ließen sich nicht speichern.',
  not_accepted: 'Der Router hat die neuen Werte nicht angenommen.',
  not_written: 'Auf dem Router war kein Platz für die Sicherung.',
  no_tools: 'Diesem Router fehlt das Werkzeug für die Probe.',
  repair_running: 'Gerade arbeitet die Selbstheilung an diesem Router. Versuche es in ein paar Minuten noch einmal.',
};

const TRY_LATER = 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.';

export const reasonText = (code: string): string => REASONS[code] ?? TRY_LATER;

export function errorText(err: unknown): string {
  const { status, code } = err instanceof TopologyFetchError ? err : { status: null, code: undefined };
  if (status === 403) return 'Das dürfen nur Administratoren.';
  if (status === 400) return 'Diese Eingabe geht nicht. Prüfe die Felder.';
  return code ? reasonText(code) : TRY_LATER;
}

// ── Problems ─────────────────────────────────────────────────────────────────────

export interface PlainFinding {
  title: string;
  advice: string;
  /** Label of the button for the ready change. */
  action: string;
}

export function findingText(f: Finding, state: DhcpState): PlainFinding {
  const data = f.data;
  const fixRouter = f.fix && 'router' in f.fix ? state.routers.find(r => r.router === f.fix?.router)?.title ?? 'Router' : 'Router';
  switch (f.kind) {
    case 'two_servers': {
      const names = (data.routers as string[]).join(' und ');
      return data.sure
        ? { title: 'Zwei Router verteilen Adressen', advice: `${names} tun das im selben Netz. Dann bekommen Geräte falsche oder doppelte Adressen und verlieren die Verbindung. Einer genügt.`, action: `${fixRouter} soll keine mehr verteilen` }
        : { title: 'Vielleicht verteilen zwei Router Adressen', advice: `${names} benutzen denselben Adressbereich. Hängen beide am selben Netz, darf nur einer verteilen. Sind es getrennte Netze, ist alles gut.`, action: `${fixRouter} soll keine mehr verteilen` };
    }
    case 'foreign_server':
      return { title: 'Ein fremdes Gerät verteilt Adressen', advice: `Das Gerät mit der Adresse ${data.ip} tut das zusätzlich zu deinem Router. Oft ist es ein alter Router oder eine FRITZ!Box. Schalte dort „DHCP-Server“ aus oder trenne das Gerät.`, action: '' };
    case 'served_elsewhere':
      return { title: 'Die Adressen kommen von einem anderen Gerät', advice: `Das Gerät mit der Adresse ${data.ip} verteilt sie, zum Beispiel eine FRITZ!Box. Feste Adressen stellst du dort ein.`, action: '' };
    case 'stopped':
      return { title: `Auf ${data.router} läuft der Dienst für Adressen nicht`, advice: 'Neue Geräte kommen so nicht ins Netz. Starte den Router neu. Hilft das nicht, stimmt etwas in seinen Einstellungen nicht.', action: '' };
    case 'paused':
      return { title: `${data.router} hält sich zurück`, advice: 'Beim Start hat er ein anderes Gerät gefunden, das Adressen verteilt. Ist das fort, starte den Router neu.', action: '' };
    case 'not_serving':
      return { title: `${data.router} verteilt keine Adressen`, advice: 'Er soll es laut Einstellung, tut es aber nicht. Meist passt der Bereich nicht zum Netz. Prüfe ihn in der Expertenansicht.', action: '' };
    case 'no_server':
      return { title: 'Hier verteilt keiner deiner Router Adressen', advice: 'Das ist richtig, wenn ein anderes Gerät es tut, zum Beispiel eine FRITZ!Box. Mit der Suche findest du es heraus.', action: '' };
    case 'full':
      return { title: 'Alle Adressen sind vergeben', advice: `${data.used} von ${data.size} sind belegt. Weitere Geräte kommen nicht ins Netz.`, action: 'Bereich vergrößern' };
    case 'nearly_full':
      return { title: 'Die Adressen werden knapp', advice: `${data.used} von ${data.size} sind belegt. Sind alle weg, kommen neue Geräte nicht mehr ins Netz.`, action: 'Bereich vergrößern' };
    case 'double_reserved':
      return { title: `Die Adresse ${data.ip} ist doppelt zugeordnet`, advice: `Sie gehört laut Router zu: ${(data.macs as string[]).map(m => nameOf(state, m)).join(', ')}. Damit kann der Dienst für Adressen beim nächsten Start ausfallen.`, action: 'Den zweiten Eintrag löschen' };
    case 'address_taken':
      return { title: `Für ${data.ip} ist ein anderes Gerät eingetragen`, advice: `Eingetragen ist ${nameOf(state, data.mac)}, benutzt wird die Adresse von ${nameOf(state, data.other)}. Ist das dasselbe Gerät, nur neu eingerichtet oder mit neuer Netzwerkkarte, ist der Eintrag veraltet: Schalte beim alten „Immer dieselbe Adresse“ aus und beim neuen ein. Sind es zwei Geräte, braucht eines eine andere Adresse.`, action: '' };
    case 'self_in_range':
      return { title: `${nameOf(state, data.mac)} hat sich seine Adresse selbst gegeben`, advice: `${data.ip} liegt in dem Bereich, den der Router verteilt. Er könnte sie noch einmal vergeben. Ordne sie fest zu, dann passiert das nicht.`, action: 'Adresse fest zuordnen' };
    default:
      return { title: 'Hier stimmt etwas nicht', advice: 'Sieh in der Expertenansicht nach.', action: '' };
  }
}

export const toneOf = (tone: Finding['tone']): SimpleTone => (tone === 'info' ? 'unknown' : tone);

const WORST = { bad: 0, warn: 1, info: 2 } as const;
export const byTone = (findings: Finding[]): Finding[] => [...findings].sort((a, b) => WORST[a.tone] - WORST[b.tone]);

/** The change shows in the row of its device, so it is seen where it was tapped. */
export const runShownBelow = (state: DhcpState): boolean => {
  const device = state.run ? findDevice(state, state.run.key) : undefined;
  return device !== undefined && device.kind !== 'router';
};

/** One sentence for the whole page. */
export function headline(state: DhcpState): { tone: SimpleTone; text: string } {
  const all = state.networks.flatMap(n => n.findings);
  const worst = all.find(f => f.tone === 'bad') ?? all.find(f => f.tone === 'warn');
  if (worst) return { tone: toneOf(worst.tone), text: findingText(worst, state).title };
  if (state.networks.length === 0) return { tone: 'unknown', text: 'Gerade antwortet kein Router' };
  const servers = [...new Set(state.networks.flatMap(n => n.routers.filter(r => r.serves).map(r => r.title)))];
  if (servers.length === 0) return { tone: 'unknown', text: 'Die Adressen kommen von einem anderen Gerät' };
  return { tone: 'ok', text: servers.length === 1 ? `${servers[0]} verteilt alle Adressen` : 'Jedes Netz bekommt seine Adressen' };
}

/** Routers that cannot be read or changed; null: nothing to say. */
export function routerNote(state: DhcpState): string | null {
  const names = (kind: string[]) => state.routers.filter(r => kind.includes(r.state)).map(r => r.title).join(', ');
  const silent = names(['unreachable', 'unreadable']);
  const limited = names(['limited']);
  const texts = [
    silent && `Keine Auskunft von: ${silent}.`,
    limited && `Ohne SSH-Zugang nur teilweise lesbar und nicht änderbar: ${limited}.`,
  ].filter(Boolean);
  return texts.length ? texts.join(' ') : null;
}

// ── A running change ─────────────────────────────────────────────────────────────

export const PHASES: ReadonlyArray<{ id: RunPhase; text: string }> = [
  { id: 'checking', text: 'Router prüfen' },
  { id: 'applying', text: 'Neue Werte einstellen, noch ohne sie zu speichern' },
  { id: 'verifying', text: 'Ausprobieren, ob es Adressen gibt' },
  { id: 'saving', text: 'Speichern' },
];

/** What the last change was about, for "Rückgängig". */
export function runTitle(run: DhcpRun, state: DhcpState): string {
  const who = run.key.includes(':') ? nameOf(state, run.key) : run.title;
  return run.lines.length ? `${who}: ${run.lines.map(l => lineText(l)).join('. ')}` : who;
}

export function runHead(run: DhcpRun): { tone: SimpleTone; text: string } {
  switch (run.state) {
    case 'running':
      return run.phase === 'going_back'
        ? { tone: 'warn', text: 'Es klappt nicht, die alten Werte kommen zurück' }
        : { tone: 'unknown', text: `${run.title} wird umgestellt` };
    case 'done':
      return { tone: 'ok', text: run.kind === 'undo' ? 'Zurückgenommen' : 'Gespeichert' };
    case 'failed':
      return { tone: 'warn', text: 'Nichts wurde geändert' };
    case 'reverted':
      return { tone: 'warn', text: 'Es bleibt alles wie vorher' };
    case 'interrupted':
      return { tone: 'warn', text: 'Home Assistant wurde neu gestartet. Der Router nimmt die Änderung von selbst zurück' };
    default:
      return { tone: 'bad', text: 'Der Router hat nicht gesagt, wie es ausging. Sieh nach, ob die Änderung in der Liste steht' };
  }
}

/** "Uhr" for today, else the date. */
export function timeText(seconds: number, now = Date.now()): string {
  const at = new Date(seconds * 1000);
  const clock = `${at.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })} Uhr`;
  return at.toDateString() === new Date(now).toDateString()
    ? clock
    : `${at.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}, ${clock}`;
}

// ── The form for a range ───────────────────────────────────────────────────────────

export interface PoolForm {
  first: string; last: string; lease_time: string; dns: string; gateway: string; options: string; ra: string; dhcpv6: string;
}

export const poolForm = (n: DhcpNet): PoolForm => ({
  first: n.first, last: n.last, lease_time: n.lease_time, dns: n.dns.join(', '), gateway: n.gateway_option ?? '',
  options: n.options.join('\n'), ra: n.ra, dhcpv6: n.dhcpv6,
});

const words = (text: string, by: RegExp): string[] => text.split(by).map(w => w.trim()).filter(Boolean);

/** Only what was changed; null when nothing was. */
export function poolChange(n: DhcpNet, form: PoolForm): Extract<DhcpChange, { kind: 'pool' }> | null {
  const old = poolForm(n);
  const now = { ...form, first: form.first.trim(), last: form.last.trim(), lease_time: form.lease_time.trim(), gateway: form.gateway.trim() };
  const changed = (field: keyof PoolForm) => now[field] !== old[field];
  const change = {
    ...(changed('first') || changed('last') ? { first: now.first, last: now.last } : {}),
    ...(changed('lease_time') ? { lease_time: now.lease_time } : {}),
    ...(changed('dns') ? { dns: words(now.dns, /[,\s]+/) } : {}),
    ...(changed('gateway') ? { gateway: now.gateway } : {}),
    ...(changed('options') ? { options: words(now.options, /\n/) } : {}),
    ...(changed('ra') ? { ra: now.ra } : {}),
    ...(changed('dhcpv6') ? { dhcpv6: now.dhcpv6 } : {}),
  };
  return Object.keys(change).length ? { kind: 'pool', router: n.router, interface: n.interface, ...change } : null;
}

/** The network a device is in, for "Immer dieselbe Adresse" anywhere in the panel. */
export function homeOf(state: DhcpState, mac: string): { network: DhcpNetwork; device: DhcpDevice } | null {
  const key = mac.toUpperCase();
  const found = state.networks.flatMap(network => network.devices.filter(d => d.mac === key).map(device => ({ network, device })));
  return found.find(f => f.device.reserved) ?? found.find(f => f.device.kind === 'lease') ?? found[0] ?? null;
}
