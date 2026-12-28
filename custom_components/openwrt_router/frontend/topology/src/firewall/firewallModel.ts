/** firewallModel.ts — wording and rules of the firewall views (no React). */

import { TopologyFetchError } from '../api';
import {
  ROUTER, type Change, type Finding, type FirewallData, type FirewallRouter, type FirewallRun, type KnownDevice, type Network, type Op,
  type PreviewRouter, type Role, type Rule, type RuleValues, type Verdict,
} from './firewallApi';

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

export const LEVEL_TONE = { bad: 'bad', warn: 'warn', hint: 'unknown' } as const;
export const SIGN: Record<Tone, string> = { ok: '✓', warn: '!', bad: '✕', unknown: '?' };

export const ROLE_LABEL: Record<Role, string> = {
  internet: 'Internet',
  home: 'Heimnetz',
  guest: 'Gäste',
  iot: 'Smart Home',
  separate: 'Eigenes, getrenntes Netz',
  vpn: 'VPN',
  unknown: 'Noch nicht festgelegt',
};
export const CHOOSABLE: Role[] = ['home', 'guest', 'iot', 'separate', 'vpn'];

export const VERDICT_LABEL: Record<Verdict, string> = {
  ACCEPT: 'Erlauben',
  REJECT: 'Ablehnen',
  DROP: 'Verwerfen',
};

// --- names -------------------------------------------------------------------------

export type Roles = Record<string, Role>;

/** What every network name means, over all routers. */
export function rolesOf(routers: FirewallRouter[]): Roles {
  const found: Roles = {};
  for (const router of routers) {
    for (const net of router.networks) {
      if (!found[net.zone] || found[net.zone] === 'unknown') found[net.zone] = net.role;
    }
  }
  return found;
}

/** Is there another network with the same purpose? Then its own name is needed, too. */
const twice = (zone: string, roles: Roles) => Object.entries(roles).some(([z, r]) => z !== zone && r === roles[zone]);

export function networkName(zone: string, roles: Roles): string {
  const role = roles[zone] ?? 'unknown';
  if (role === 'unknown' || role === 'separate') return `Netz „${zone}“`;
  return twice(zone, roles) ? `${ROLE_LABEL[role]} „${zone}“` : ROLE_LABEL[role];
}

/** The network as somebody who wants to go somewhere. */
export function sourceText(zone: string, roles: Roles): string {
  const role = roles[zone] ?? 'unknown';
  if (twice(zone, roles)) return `Geräte im Netz „${zone}“`;
  if (role === 'home') return 'Geräte im Heimnetz';
  if (role === 'guest') return 'Gäste';
  if (role === 'iot') return 'Smart-Home-Geräte';
  if (role === 'vpn') return 'Geräte im VPN';
  if (role === 'internet') return 'Fremde aus dem Internet';
  return `Geräte im Netz „${zone}“`;
}

/** The network as a place to go to. */
export function destText(dest: string, roles: Roles): string {
  if (dest === ROUTER) return 'an die Einstellungen des Routers';
  const role = roles[dest] ?? 'unknown';
  if (twice(dest, roles)) return `ins Netz „${dest}“`;
  if (role === 'internet') return 'ins Internet';
  if (role === 'home') return 'ins Heimnetz';
  if (role === 'guest') return 'ins Gäste-Netz';
  if (role === 'iot') return 'zu den Smart-Home-Geräten';
  if (role === 'vpn') return 'ins VPN';
  return `ins Netz „${dest}“`;
}

export function changeText(change: Change, roles: Roles): string {
  const from = sourceText(change.src, roles);
  const to = destText(change.dest, roles);
  return change.allowed ? `${from} dürfen ${to}.` : `${from} dürfen nicht mehr ${to}.`;
}

/** The same change on several routers is one line. */
export function changeLines(changes: Change[], roles: Roles): string[] {
  return [...new Set(changes.map(c => changeText(c, roles)))];
}

/** What a change is about: who may go where now, or what the person asked for. */
export function runLines(run: Pick<FirewallRun, 'changes' | 'title' | 'undo'>, roles: Roles): string[] {
  if (run.changes.length > 0) return changeLines(run.changes, roles);
  return run.title ? [run.undo ? `Zurückgenommen: ${run.title}` : run.title] : [];
}

// --- all routers as one network ---------------------------------------------------------

export interface FleetException {
  rule: Rule;
  /** The routers that have it, so that one switch turns it everywhere. */
  routers: string[];
}

export interface FleetRow {
  src: string;
  dest: string;
  /** null = the routers do not agree. */
  allowed: boolean | null;
  routers: Array<{ id: string; name: string; allowed: boolean }>;
  exceptions: FleetException[];
  /** Router services a network needs (names, addresses) are open although the rest is closed. */
  basics: boolean;
}

export interface FleetNetwork {
  zone: string;
  role: Role;
  chosen: boolean;
  addresses: string[];
  rows: FleetRow[];
}

const read = (data: FirewallData) => data.routers.filter(r => r.state === 'ok');
const liveIn = (router: FirewallRouter, zone: string) => zone === ROUTER || router.networks.some(n => n.zone === zone && n.live);

/** Ping, names and addresses: every network has these, they are no exception to talk about. */
export function everyday(rule: Rule): boolean {
  if (rule.owner === 'standard') return true;
  if (rule.proto.length > 0 && rule.proto.every(p => ['icmp', 'ipv6-icmp', 'icmpv6', 'igmp'].includes(p))) return true;
  return rule.dest === null && rule.target === 'ACCEPT' && ['53', '67', '68', '67-68', '546', '547', '546-547', '5353'].includes(rule.dest_port ?? '');
}

function exceptionsOf(routers: FirewallRouter[], src: string, dest: string): FleetException[] {
  const found = new Map<string, FleetException>();
  for (const router of routers) {
    const row = router.access.find(a => a.src === src && a.dest === dest);
    for (const rule of router.rules ?? []) {
      // a switched-off rule stays visible, so that it can be switched on again
      const off = !rule.enabled && rule.src === src && (rule.dest ?? ROUTER) === dest;
      if (rule.owner === 'ports' || everyday(rule) || !(off || row?.exceptions.includes(rule.key))) continue;
      const known = found.get(rule.key);
      if (known) known.routers.push(router.id);
      else found.set(rule.key, { rule, routers: [router.id] });
    }
  }
  return [...found.values()];
}

const ORDER: Role[] = ['home', 'guest', 'iot', 'separate', 'vpn', 'unknown', 'internet'];
const DEST_ORDER: Role[] = ['internet', 'home', 'iot', 'guest', 'separate', 'vpn', 'unknown'];

/** Every network that is used somewhere, with one answer for all routers. */
export function fleetNetworks(data: FirewallData): FleetNetwork[] {
  const routers = read(data);
  const roles = rolesOf(routers);
  const zones = Object.keys(roles).filter(z => routers.some(r => liveIn(r, z)));
  const sources = zones.filter(z => roles[z] !== 'internet').sort((a, b) => ORDER.indexOf(roles[a]) - ORDER.indexOf(roles[b]));
  return sources.map(src => {
    const dests = [...zones.filter(z => z !== src).sort((a, b) => DEST_ORDER.indexOf(roles[a]) - DEST_ORDER.indexOf(roles[b])), ROUTER];
    const rows = dests.flatMap(dest => {
      const having = routers.filter(r => liveIn(r, src) && liveIn(r, dest));
      const answers = having.flatMap(r => {
        const row = r.access.find(a => a.src === src && a.dest === dest);
        return row ? [{ id: r.id, name: r.name, allowed: row.allowed, met: row.needs_met }] : [];
      });
      if (answers.length === 0) return [];
      const same = answers.every(a => a.allowed === answers[0].allowed);
      return [{
        src, dest, allowed: same ? answers[0].allowed : null,
        routers: answers.map(({ id, name, allowed }) => ({ id, name, allowed })),
        exceptions: exceptionsOf(having, src, dest),
        basics: dest === ROUTER && answers.every(a => a.met),
      }];
    });
    const nets = routers.flatMap(r => r.networks.filter(n => n.zone === src && n.live));
    return {
      zone: src, role: roles[src], chosen: nets.some(n => n.role_chosen),
      addresses: [...new Set(nets.flatMap(n => n.addresses))], rows,
    };
  });
}

/** The rows "Einfach" shows: the home network always reaches the router, and an unused way into a VPN is no topic. */
export function simpleRows(net: FleetNetwork, roles: Roles): FleetRow[] {
  return net.rows.filter(row => {
    if (row.dest === ROUTER) return net.role !== 'home' || row.allowed !== true;
    return roles[row.dest] !== 'vpn' || row.allowed !== false;
  });
}

/** One sentence on what a network may do. */
export function networkSentence(net: FleetNetwork, roles: Roles): string {
  const open = net.rows.filter(r => r.dest !== ROUTER && r.allowed === true);
  const names = open.map(r => networkName(r.dest, roles));
  if (net.rows.length === 0) return 'Hier entscheidet kein ausgelesener Router.';
  if (names.length === 0) return 'Kommt in kein anderes Netz.';
  if (open.length === 1 && roles[open[0].dest] === 'internet') return 'Kommt nur ins Internet.';
  return `Kommt hierhin: ${names.join(', ')}.`;
}

// --- is it safe? ----------------------------------------------------------------------------

export interface FleetFinding extends Finding {
  routers: Array<{ id: string; name: string }>;
}

/** The same finding with the same fix on several routers is one. Worst first. */
export function fleetFindings(data: FirewallData): FleetFinding[] {
  const found = new Map<string, FleetFinding>();
  for (const router of data.routers) {
    for (const finding of router.findings) {
      const id = `${finding.id}|${JSON.stringify(finding.ops)}`;
      const at = { id: router.id, name: router.name };
      const known = found.get(id);
      if (known) known.routers.push(at);
      else found.set(id, { ...finding, id, routers: [at] });
    }
  }
  const order = { bad: 0, warn: 1, hint: 2 };
  return [...found.values()].sort((a, b) => order[a.level] - order[b.level]);
}

export interface FindingText { title: string; why: string; fix: string | null }

export function findingText(f: Finding, roles: Roles): FindingText {
  const who = f.src ? sourceText(f.src, roles) : '';
  const net = f.src ? networkName(f.src, roles) : '';
  switch (f.kind) {
    case 'off': return {
      title: 'Die Firewall ist ausgeschaltet',
      why: 'Dieser Router trennt gerade kein Netz und hält nichts aus dem Internet ab.',
      fix: 'Schalte die Firewall in der Oberfläche des Routers unter „System“, „Systemstart“ wieder ein.',
    };
    case 'internet_to_router': return {
      title: 'Der Router ist aus dem Internet erreichbar',
      why: 'Fremde können seine Anmeldeseite öffnen und Passwörter ausprobieren.',
      fix: 'Vorschlag: Anfragen aus dem Internet an den Router ablehnen. Portfreigaben bleiben.',
    };
    case 'internet_to_network': return {
      title: 'Ein Netz ist aus dem Internet offen',
      why: `Fremde können Geräte im Netz „${f.dest}“ direkt erreichen.`,
      fix: f.ops.length > 0 ? 'Vorschlag: diese Verbindung sperren. Portfreigaben bleiben.' : 'Eine eigene Regel erlaubt das. Schalte sie in „Experte“ aus.',
    };
    case 'all_forwarded': return {
      title: 'Alle Netze dürfen überallhin',
      why: 'Was keine Regel verbietet, lässt der Router durch. Auch Gäste kommen dann ins Heimnetz.',
      fix: 'Vorschlag: nur noch erlauben, was ausdrücklich eingeschaltet ist.',
    };
    case 'router_admin': return {
      title: `${who} können die Einstellungen des Routers öffnen`,
      why: 'Mit dem Passwort oder einer Sicherheitslücke könnte jemand das ganze Netz ändern.',
      fix: f.ops.length > 0 ? 'Vorschlag: sperren. Internet, Namen und Adressen gehen weiter.' : 'Eine eigene Regel erlaubt das. Schalte sie in „Experte“ aus, wenn du sie nicht brauchst.',
    };
    case 'no_basics': return {
      title: `${net}: neue Geräte bekommen keine Adresse`,
      why: 'Der Router lehnt die Fragen nach Adresse (DHCP) oder Namen (DNS) ab. Dann geht dort meist auch das Internet nicht.',
      fix: 'Vorschlag: genau diese zwei Dienste erlauben.',
    };
    case 'into_home': return {
      title: `${who} kommen ins Heimnetz`,
      why: roles[f.src ?? ''] === 'guest'
        ? 'Besuch kann damit deine Computer, Drucker und Speicher erreichen.'
        : 'Ein unsicheres Gerät könnte damit deine Computer angreifen.',
      fix: f.ops.length > 0 ? 'Vorschlag: sperren. Einzelne Geräte kannst du danach wieder freigeben.' : null,
    };
    case 'upstream_open': return {
      title: `${who} erreichen das Netz vor diesem Router`,
      why: `Vor dem Router hängt noch ein Netz (${f.net ?? ''}), zum Beispiel eine FRITZ!Box. Der Weg ins Internet führt dort hindurch.`,
      fix: 'Vorschlag: dieses Netz sperren, das Internet bleibt frei.',
    };
    default: return {
      title: `Wofür ist das Netz „${f.src ?? ''}“?`,
      why: 'Ohne diese Angabe lässt sich nicht sagen, ob es sicher eingestellt ist.',
      fix: null,
    };
  }
}

export interface Head { tone: Tone; title: string; sub: string }

export function firewallHead(data: FirewallData): Head {
  const findings = fleetFindings(data);
  const bad = findings.filter(f => f.level === 'bad');
  const warn = findings.filter(f => f.level === 'warn');
  const unread = data.routers.filter(r => r.state === 'unreadable' || r.state === 'unreachable');
  if (bad.length + warn.length > 0) {
    const count = bad.length + warn.length;
    return {
      tone: bad.length > 0 ? 'bad' : 'warn',
      title: count === 1 ? 'Eine Stelle ist nicht sicher eingestellt' : `${count} Stellen sind nicht sicher eingestellt`,
      sub: count === 1 ? 'Unten steht, was du dagegen tun kannst.' : 'Unten steht, was du dagegen tun kannst, das Wichtigste zuerst.',
    };
  }
  if (data.routers.length === 0 || unread.length === data.routers.length) {
    return { tone: 'unknown', title: 'Die Firewall ließ sich nicht lesen', sub: 'Unten steht, woran es liegt.' };
  }
  if (unread.length > 0) {
    return { tone: 'unknown', title: 'Nicht alle Router haben geantwortet', sub: 'Bei den übrigen ist alles in Ordnung.' };
  }
  if (!data.routers.some(r => r.state === 'ok')) {
    return { tone: 'unknown', title: 'Auf keinem Router läuft eine Firewall', sub: 'Dann trennt etwas anderes deine Netze, zum Beispiel die Box deines Anbieters.' };
  }
  return { tone: 'ok', title: 'Deine Netze sind sicher eingestellt', sub: 'Jedes Netz kommt nur dorthin, wo es hin soll.' };
}

export function routerStateText(router: FirewallRouter): string | null {
  switch (router.state) {
    case 'unreachable': return `${router.name} antwortet gerade nicht.`;
    case 'unreadable': return `${router.name} gibt seine Firewall nicht heraus. Das Recht zum Lesen von „uci firewall“ oder der SSH-Zugang fehlt.`;
    case 'none': return `${router.name} hat keine Firewall eingerichtet. Bei einem reinen WLAN-Router ist das üblich.`;
    case 'off': return `Auf ${router.name} ist die Firewall ausgeschaltet.`;
    default: return null;
  }
}

// --- rules in words -----------------------------------------------------------------------------

const DAY: Record<string, string> = { Mon: 'Mo', Tue: 'Di', Wed: 'Mi', Thu: 'Do', Fri: 'Fr', Sat: 'Sa', Sun: 'So' };
export const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export const dayLabel = (day: string): string => DAY[day] ?? day;

const plain = (address: string) => address.replace(/\/32$|\/128$/, '');

export function deviceName(value: string, devices: KnownDevice[]): string {
  const want = plain(value).toLowerCase();
  return devices.find(d => d.ip === want || d.mac.toLowerCase() === want)?.name ?? plain(value);
}

export function protocolText(rule: Pick<Rule, 'proto'>): string {
  if (rule.proto.length === 0 || rule.proto.includes('all')) return 'alles';
  return rule.proto.map(p => p.toUpperCase()).join(', ');
}

export function timeText(rule: Pick<Rule, 'weekdays' | 'start_time' | 'stop_time'>): string | null {
  const days = rule.weekdays.map(dayLabel).join(', ');
  const from = rule.start_time?.slice(0, 5);
  const to = rule.stop_time?.slice(0, 5);
  const hours = from && to ? `${from} bis ${to} Uhr` : from ? `ab ${from} Uhr` : to ? `bis ${to} Uhr` : '';
  return [days, hours].filter(Boolean).join(', ') || null;
}

/** What a rule covers, without who and where to: "Drucker, Port 631". */
export function ruleDetail(rule: Rule, devices: KnownDevice[], withProtocol = true): string {
  const from = [...rule.src_mac, ...rule.src_ip].map(v => deviceName(v, devices));
  const to = rule.dest_ip.map(v => deviceName(v, devices));
  const parts = [
    from.length > 0 ? `nur von ${from.join(', ')}` : null,
    to.length > 0 ? `nur zu ${to.join(', ')}` : null,
    rule.dest_port ? `Port ${rule.dest_port}` : null,
    withProtocol && rule.proto.length > 0 && !rule.proto.includes('all') && !(rule.dest_port && rule.proto.length === 2) ? protocolText(rule) : null,
    rule.family === 'any' ? null : rule.family === 'ipv4' ? 'nur IPv4' : 'nur IPv6',
    timeText(rule),
    rule.more.length > 0 ? 'mit weiteren Bedingungen' : null,
  ];
  return parts.filter(Boolean).join(' · ') || (withProtocol ? 'alle Geräte und Dienste' : '—');
}

export const ruleName = (rule: Pick<Rule, 'name'>): string => rule.name || 'Regel ohne Namen';

// --- the form --------------------------------------------------------------------------------------

export const PROTO_CHOICES: Array<{ id: string; label: string; proto: string[] }> = [
  { id: 'all', label: 'Alles', proto: ['all'] },
  { id: 'tcp udp', label: 'TCP und UDP', proto: ['tcp', 'udp'] },
  { id: 'tcp', label: 'TCP', proto: ['tcp'] },
  { id: 'udp', label: 'UDP', proto: ['udp'] },
  { id: 'icmp', label: 'ICMP (Ping)', proto: ['icmp'] },
];

export interface RuleDraft {
  name: string;
  target: Verdict;
  src: string;
  dest: string;
  proto: string;
  ports: string;
  srcMac: string[];
  srcIp: string;
  destIp: string;
  family: 'any' | 'ipv4' | 'ipv6';
  weekdays: string[];
  start: string;
  stop: string;
  first: boolean;
}

const split = (text: string) => text.split(/[\s,;]+/).filter(Boolean);

export function emptyDraft(src: string, dest: string): RuleDraft {
  return {
    name: '', target: 'ACCEPT', src, dest, proto: 'tcp udp', ports: '', srcMac: [], srcIp: '', destIp: '', family: 'any',
    weekdays: [], start: '', stop: '', first: false,
  };
}

export function draftOf(rule: Rule): RuleDraft {
  return {
    name: rule.name, target: rule.target as Verdict, src: rule.src ?? '*', dest: rule.dest ?? ROUTER,
    proto: rule.proto.join(' ') || 'all', ports: rule.dest_port ?? '', srcMac: rule.src_mac, srcIp: rule.src_ip.join(', '),
    destIp: rule.dest_ip.join(', '), family: rule.family, weekdays: rule.weekdays, start: rule.start_time?.slice(0, 5) ?? '',
    stop: rule.stop_time?.slice(0, 5) ?? '', first: false,
  };
}

/** null = fine; the router checks everything again. */
export function draftProblem(draft: RuleDraft): string | null {
  if (!draft.name.trim()) return 'Gib der Regel einen Namen, damit du sie später wiederfindest.';
  if (draft.dest !== ROUTER && draft.dest === draft.src) return '„Von“ und „Nach“ sind dasselbe Netz. Innerhalb eines Netzes entscheidet diese Firewall nicht.';
  if (draft.ports.trim()) {
    if (!['tcp udp', 'udp tcp', 'tcp', 'udp'].includes(draft.proto)) return 'Ein Port gehört zu TCP oder UDP. Wähle das Protokoll oder lass den Port leer.';
    const fits = split(draft.ports).every(p => {
      const m = /^(\d{1,5})(?:-(\d{1,5}))?$/.exec(p);
      return m !== null && Number(m[1]) > 0 && Number(m[1]) <= Number(m[2] ?? m[1]) && Number(m[2] ?? m[1]) <= 65535;
    });
    if (!fits) return 'Der Port ist eine Zahl von 1 bis 65535, zum Beispiel 80 oder 5000-5010.';
  }
  if (draft.dest === ROUTER && draft.destIp.trim()) return 'Ein Zielgerät passt nur, wenn „Nach“ ein Netz ist.';
  if (draft.start && draft.start === draft.stop) return 'Anfang und Ende sind gleich.';
  return null;
}

export function draftValues(draft: RuleDraft, enabled = true): RuleValues {
  return {
    name: draft.name.trim(), target: draft.target, src: draft.src, dest: draft.dest === ROUTER ? null : draft.dest,
    proto: split(draft.proto), dest_port: split(draft.ports), src_mac: draft.srcMac, src_ip: split(draft.srcIp), dest_ip: split(draft.destIp),
    family: draft.family, weekdays: draft.weekdays, start_time: draft.start || null, stop_time: draft.stop || null, enabled,
  };
}

const number = (ip: string) => ip.split('.').reduce((n, part) => n * 256 + Number(part), 0);

/** Is an IPv4 address in one of these networks ("192.0.2.1/24")? */
export function inNetwork(ip: string, addresses: string[]): boolean {
  if (!/^\d+(\.\d+){3}$/.test(ip)) return false;
  return addresses.some(a => {
    const [base, mask] = a.split('/');
    if (!/^\d+(\.\d+){3}$/.test(base)) return false;
    const size = 2 ** (32 - Number(mask));
    return Math.floor(number(ip) / size) === Math.floor(number(base) / size);
  });
}

/** "Guests may use the printer": everything from one network to one device. */
export function deviceRule(src: string, dest: string, device: KnownDevice, roles: Roles): Op {
  const label = device.name ?? device.ip;
  return {
    op: 'rule',
    values: {
      ...draftValues(emptyDraft(src, dest)), proto: ['all'], dest_ip: [device.ip],
      name: `${networkName(src, roles)} zu ${label}`.replace(/[„“]/g, '').slice(0, 60),
    },
  };
}

// --- which routers -----------------------------------------------------------------------------------

/** The routers an operation fits on: the same networks, or the same rule. */
export function routersFor(data: FirewallData, op: Op): string[] {
  const has = (r: FirewallRouter, zone: string | null | undefined) =>
    !zone || zone === '*' || zone === ROUTER || r.networks.some(n => n.zone === zone);
  return read(data).filter(r => {
    switch (op.op) {
      case 'enable': case 'delete': case 'move':
        return [...(r.rules ?? []), ...(r.forwardings ?? [])].some(x => x.key === op.key);
      case 'rule':
        return op.key ? (r.rules ?? []).some(x => x.key === op.key) : has(r, op.values.src) && has(r, op.values.dest);
      case 'policy': return has(r, op.zone);
      case 'basics': return has(r, op.src);
      default: return has(r, op.src) && has(r, op.dest);
    }
  }).map(r => r.id);
}

// --- the change ----------------------------------------------------------------------------------------

export function warningText(warning: PreviewRouter['warnings'][number], roles: Roles): string {
  const who = warning.src ? sourceText(warning.src, roles) : '';
  switch (warning.code) {
    case 'internet_lost': return `${who} haben danach kein Internet mehr.`;
    case 'admin_open': return `${who} können danach die Einstellungen des Routers öffnen.`;
    case 'home_open': return `${who} erreichen danach alle Geräte im Heimnetz.`;
    case 'basics_lost': return `${who} bekommen danach vom Router keine Adressen oder Namen mehr. Ohne Ersatz geht dort nichts mehr.`;
    case 'home_admin_lost': return 'Aus dem Heimnetz lässt sich der Router danach nicht mehr einstellen.';
    case 'standard_off': return `„${warning.src}“ ist eine Standardregel von OpenWrt. Ohne sie kann das Internet oder IPv6 ausfallen.`;
    default: return 'Der Router meldet eine Besonderheit.';
  }
}

/** Why a router does not take the change, in words. */
export function refusalText(code: string, detail: string | null = null): string {
  switch (code) {
    case 'locks_out': return 'Damit würde Home Assistant den Router nicht mehr erreichen. Das wird nicht gemacht.';
    case 'opens_internet': return 'Damit wäre etwas aus dem Internet offen. Dafür gibt es die Portfreigaben.';
    case 'belongs_to_ports': return 'Das ist eine Portfreigabe. Du änderst sie unter „Portfreigaben“.';
    case 'standard_rule': return 'Das ist eine Standardregel von OpenWrt. Sie lässt sich ausschalten, aber nicht ändern oder löschen.';
    case 'rule_decides': return detail ? `Die Regel „${detail}“ entscheidet hier zuerst. Ändere sie in „Experte“.` : 'Eine andere Regel entscheidet hier zuerst. Ändere sie in „Experte“.';
    case 'policy_decides': return 'Hier gilt die Grundeinstellung „alles erlauben“. Stelle sie in „Experte“ um.';
    case 'unknown_network': return 'Dieses Netz gibt es hier nicht.';
    case 'nothing_changes': return 'Hier ist es schon so eingestellt.';
    case 'config_changed': return 'Die Firewall wurde inzwischen geändert. Lies sie neu ein und versuche es noch einmal.';
    case 'changed_since': return 'Die Firewall wurde seitdem noch einmal geändert. Zurücknehmen würde auch das löschen.';
    case 'unsaved_changes': return 'Auf dem Router liegen Änderungen, die noch niemand gespeichert hat. Speichere oder verwirf sie zuerst in seiner Oberfläche.';
    case 'not_running': return 'Die Firewall läuft auf diesem Router nicht.';
    case 'old_openwrt': return 'Dieser Router hat noch die alte Firewall. Ändern geht erst ab OpenWrt 22.03.';
    case 'bad_rules': return 'Der Router versteht die neuen Regeln nicht. Es bleibt alles, wie es war.';
    case 'login_refused': return 'Der Router nimmt die Anmeldung über SSH nicht an. Zum Ändern wird sie gebraucht.';
    case 'not_root': return 'Zum Ändern braucht der hinterlegte Benutzer alle Rechte auf dem Router (root).';
    case 'no_answer': return 'Der Router antwortet nicht über SSH. Zum Ändern wird dieser Zugang gebraucht.';
    case 'busy': return 'Hier läuft schon eine Änderung.';
    case 'unreadable': return 'Der Router gibt seine Firewall nicht heraus.';
    case 'bad_address': return 'Eine Adresse stimmt nicht.';
    case 'bad_port': return 'Ein Port stimmt nicht.';
    case 'bad_mac': return 'Eine Geräteadresse (MAC) stimmt nicht.';
    case 'bad_time': return 'Die Zeiten passen nicht zusammen.';
    case 'bad_name': return 'Der Name ist leer oder zu lang.';
    case 'port_needs_protocol': return 'Ein Port gehört zu TCP oder UDP.';
    case 'revert_failed': return 'Der Router konnte die alten Regeln nicht wieder laden. Starte ihn neu, dann gelten sie.';
    case 'not_editable': return 'Das lässt sich hier nicht ändern.';
    default: return 'Der Router hat die Änderung nicht angenommen.';
  }
}

/** A request that failed. */
export function errorText(err: unknown): string {
  if (err instanceof TopologyFetchError) {
    switch (err.code) {
      case 'not_allowed': return 'Das Ändern ist noch ausgeschaltet.';
      case 'preview_expired': return 'Das hat zu lange gedauert. Versuche es noch einmal.';
      case 'others_at_work': return 'Gerade läuft ein Router-Update oder eine Passwort-Änderung. Warte, bis sie fertig ist.';
      case 'not_ready': return 'Noch einen Moment, die Router werden gerade geprüft.';
      case 'no_undo': return 'Das lässt sich nicht mehr zurücknehmen.';
      case undefined: break;
      default: return refusalText(err.code);
    }
    if (err.status === 403) return 'Die Firewall dürfen nur Administratoren sehen.';
    if (err.status === 404) return 'Die Firewall gibt es hier erst nach einem Neustart von Home Assistant.';
  }
  return 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.';
}

export const PHASE_TEXT: Record<FirewallRun['phase'], string> = {
  applying: 'Die neuen Regeln werden geladen …',
  checking: 'Home Assistant prüft, ob alle Router noch erreichbar sind …',
  waiting: 'Läuft auf Probe. Geht noch alles?',
  saving: 'Wird gespeichert …',
  going_back: 'Die alten Regeln werden wieder geladen …',
};

export function resultText(run: FirewallRun): Head {
  const why = run.reason === 'taken_back' ? 'Du hast es zurückgenommen.'
    : run.reason === 'not_confirmed' ? 'Niemand hat „Behalten“ gedrückt. Zur Sicherheit gelten wieder die alten Regeln.'
      : run.reason === 'not_reachable' ? 'Ein Router war mit den neuen Regeln nicht mehr erreichbar.'
        : run.reason === 'others_not_reachable' ? 'Ein anderer Router war danach nicht mehr erreichbar.'
          : run.reason === 'not_as_planned' || run.reason === 'not_applied' ? 'Auf einem Router galt nicht, was geplant war.'
            : run.reason === 'repair_running' ? 'Die Selbstheilung arbeitet gerade an einem der Router.'
              : 'Ein Router hat die Änderung nicht angenommen.';
  switch (run.state) {
    case 'done': return run.undo
      ? { tone: 'ok', title: 'Zurückgenommen und gespeichert', sub: 'Es gelten wieder die Regeln von vorher.' }
      : { tone: 'ok', title: 'Gespeichert', sub: 'Verbindungen, die schon liefen, können bis zum nächsten Aufbau weitergehen.' };
    case 'failed': return { tone: 'warn', title: 'Nichts geändert', sub: why };
    case 'reverted': return { tone: 'warn', title: 'Es gelten wieder die alten Regeln', sub: why };
    case 'interrupted': return { tone: 'warn', title: 'Abgebrochen', sub: 'Home Assistant wurde neu gestartet. Die Router haben von selbst wieder die alten Regeln geladen.' };
    default: return { tone: 'bad', title: 'Nicht alle Router haben es übernommen', sub: 'Die Liste zeigt, welche Regeln wo gelten.' };
  }
}

export const RUN_ROUTER_TEXT: Record<FirewallRun['routers'][number]['state'], string> = {
  waiting: 'wartet',
  tried: 'läuft auf Probe',
  saved: 'gespeichert',
  old: 'alte Regeln',
  unclear: 'unklar, bitte nachsehen',
  error: 'nicht geändert',
};

/** Seconds left as "2:05". */
export function leftText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function readAtText(seconds: number): string {
  return new Date(seconds * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

/** The networks of a router that are used there, or all of them. */
export const usedNetworks = (router: FirewallRouter): Network[] => router.networks.filter(n => n.live);
