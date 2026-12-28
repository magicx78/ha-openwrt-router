/** assistModel.ts — rules and words of the assistant. Pure functions, no React. */

import { clientDisplayName } from '../utils/clientName';
import type { PortSwitch } from '../openings/openingsApi';
import type { CheckResult, Draft, EditInfo, EditRouter, HomeDevice, PortPart, Protocol } from './assistApi';
import type { Service } from './services';

export type Step = 'allow' | 'service' | 'ports' | 'safe' | 'device' | 'time' | 'check' | 'done';

/** The way through the assistant; only what this choice needs. */
export function stepsFor(router: EditRouter, service: Service | null): Step[] {
  return [
    ...(router.allowed ? [] : ['allow' as const]), 'service',
    ...(service?.id === 'other' ? ['ports' as const] : []),
    ...(service?.why ? ['safe' as const] : []),
    'device', 'time', 'check', 'done',
  ];
}

export interface TimeChoice {
  hours: number | null;
  label: string;
  /** Inside a sentence. */
  text: string;
  hint: string;
}

const CLOSES = 'Schließt sich danach von selbst.';

export const TIMES: TimeChoice[] = [
  { hours: 4, label: '4 Stunden', text: 'für 4 Stunden', hint: CLOSES },
  { hours: 24, label: 'Einen Tag', text: 'für einen Tag', hint: CLOSES },
  { hours: 168, label: 'Eine Woche', text: 'für eine Woche', hint: CLOSES },
  { hours: null, label: 'Dauerhaft', text: 'dauerhaft', hint: 'Bleibt offen, bis du ihn ausschaltest oder löschst.' },
];

export const timeText = (hours: number | null): string => TIMES.find(t => t.hours === hours)?.text ?? '';

export function deviceName(d: HomeDevice): string {
  if (!d.mac) return `Gerät ${d.ip}`;
  return clientDisplayName({ mac: d.mac, haName: d.ha_name ?? undefined, hostname: d.hostname ?? undefined, manufacturer: d.manufacturer ?? undefined });
}

/** Devices for the choice, by name. Home Assistant is known even when no router lists it. */
export function devicesFor(info: EditInfo): Array<HomeDevice & { label: string; isHa: boolean }> {
  const ha = info.home_assistant.ip;
  const known = ha && !info.devices.some(d => d.ip === ha) ? [{ ip: ha }, ...info.devices] : info.devices;
  return known
    .map(d => ({ ...d, isHa: d.ip === ha, label: d.ip === ha ? 'Home Assistant (dieses hier)' : deviceName(d) }))
    .sort((a, b) => Number(b.isHa) - Number(a.isHa) || a.label.localeCompare(b.label, 'de'));
}

/** "8123, 5000-5010" -> parts; null = not understood (the backend checks again). */
export function parsePorts(text: string, protocols: Protocol[]): PortPart[] | null {
  const words = text.split(/[\s,;]+/).filter(Boolean);
  if (words.length === 0 || words.length > 8) return null;
  const parts: PortPart[] = [];
  for (const word of words) {
    const match = /^(\d{1,5})(?:[-:–](\d{1,5}))?$/.exec(word);
    if (!match) return null;
    const [from, to] = [Number(match[1]), Number(match[2] ?? match[1])];
    if (from < 1 || to > 65535 || from > to) return null;
    parts.push({ protocols, outside: from === to ? String(from) : `${from}-${to}` });
  }
  return parts;
}

export const protocolName = (protocols: string[]): string =>
  (protocols.length > 1 ? 'TCP und UDP' : (protocols[0] ?? '').toUpperCase());

export const partsText = (parts: PortPart[]): string => parts.map(p => `${p.outside} (${protocolName(p.protocols)})`).join(', ');

/** The same access on another outside port; only for a single port. */
export function movedTo(draft: Draft, port: number): Draft {
  const [part] = draft.parts;
  return { ...draft, parts: [{ ...part, outside: String(port), inside: part.inside ?? part.outside }] };
}

export interface Finding { tone: 'ok' | 'warn' | 'bad'; text: string }

const taken = (c: CheckResult['conflicts'][number]): string => {
  const name = c.name || 'ohne Namen';
  if (c.origin === 'upnp') return `Port ${c.ports} hat ein Gerät selbst geöffnet („${name}“).`;
  return c.enabled ? `Port ${c.ports} benutzt schon „${name}“.` : `Port ${c.ports} gehört zur ausgeschalteten Freigabe „${name}“.`;
};

/** What the look at the router found, the worst first. */
export function findings(check: CheckResult, service: Service | null): Finding[] {
  const list: Finding[] = [];
  if (check.conflicts.length > 0) {
    check.conflicts.forEach(c => list.push({ tone: 'bad', text: taken(c) }));
  } else {
    list.push({ tone: 'ok', text: 'Der Port ist frei.' });
  }
  if (check.answers === false) {
    list.push({ tone: 'warn', text: 'Auf dem Gerät antwortet gerade nichts. Ist es eingeschaltet und das Programm gestartet? Du kannst trotzdem weitermachen.' });
  } else if (check.answers) {
    list.push({ tone: 'ok', text: 'Der Dienst auf dem Gerät antwortet.' });
  }
  const { state, ip } = check.fixed_address;
  if (state === 'fixed' || state === 'self') list.push({ tone: 'ok', text: 'Das Gerät behält immer dieselbe Adresse.' });
  else if (state === 'other') {
    list.push({ tone: 'warn', text: `Im Router ist für das Gerät die Adresse ${ip} fest eingetragen, gerade hat es noch eine andere. Schalte das Gerät einmal aus und wieder ein und fange dann hier neu an, sonst geht der Zugang bald ins Leere.` });
  } else if (state === 'changes') {
    list.push({ tone: 'warn', text: 'Das Gerät kann nach einiger Zeit eine andere Adresse bekommen, dann geht der Zugang ins Leere. Gib ihm im Router eine feste Adresse.' });
  } else {
    list.push({ tone: 'warn', text: 'Ob das Gerät immer dieselbe Adresse behält, weiß das Panel nicht. Geht der Zugang später nicht mehr, prüfe das zuerst.' });
  }
  if (check.upstream === 'cgnat') {
    list.push({ tone: 'bad', text: 'Dein Anbieter teilt sich deine Internet-Adresse mit anderen Kunden. Von außen kommt deshalb niemand an, auch mit dieser Freigabe nicht. Frage den Anbieter nach einer eigenen IPv4-Adresse oder nimm den sicheren Weg.' });
  } else if (check.upstream === 'router') {
    list.push({ tone: 'warn', text: 'Vor deinem Router steht noch ein Gerät, zum Beispiel eine FRITZ!Box. Dort ist auch etwas einzutragen. Was genau, zeigt der letzte Schritt.' });
  }
  if (service?.id === 'wireguard') list.push({ tone: 'ok', text: 'Ein VPN zu Hause ist ein guter Grund für eine Freigabe.' });
  const rank = { bad: 0, warn: 1, ok: 2 };
  return list.sort((a, b) => rank[a.tone] - rank[b.tone]);
}

/** Where to go from outside: an address for a browser, else name and port. */
export function outsideAddress(draft: Draft, service: Service | null, router: EditRouter, check: CheckResult | null): string | null {
  const host = router.hosts[0] ?? (check?.upstream === 'none' ? check.wan_ip : null);
  if (!host) return null;
  const port = draft.parts[0].outside;
  if (port.includes('-')) return host;
  if (!service?.scheme) return `${host}:${port}`;
  const usual = service.scheme === 'https' ? '443' : '80';
  return `${service.scheme}://${host}${port === usual ? '' : `:${port}`}`;
}

/** All forwards that belong to the same access: made together, removed together. */
export function accessOf(line: PortSwitch, all: PortSwitch[]): { sections: string[]; name: string } {
  const same = line.group ? all.filter(s => s.group === line.group) : [line];
  return {
    sections: same.map(s => s.section),
    // the backend names the parts "PlayStation 3478-3480 TCP"
    name: same.length > 1 ? line.name.replace(/ \d+(-\d+)? (TCP|UDP|TCP\/UDP)$/, '') : line.name,
  };
}

export const removedText = (at: number): string =>
  new Date(at * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
