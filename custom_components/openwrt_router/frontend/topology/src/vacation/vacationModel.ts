/** vacationModel.ts — the words of the holiday mode and what a choice means. */

import type { Tone } from '../simple/simpleModel';
import type { PortKey, VacationAdminData, VacationData, VacationNetwork, VacationNews, VacationPort, VacationStart, VacationSummary } from './vacationApi';

export interface VacationHead { tone: Tone; title: string; sub: string }

/** "2027-01-04T18:00:00+01:00" as written there: Home Assistant's own time. */
export function momentText(iso: string): string {
  const [, y, m, d, time] = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)/.exec(iso) ?? [];
  return y ? `${d}.${m}.${y}, ${time}` : iso;
}

export function vacationHead(d: VacationData): VacationHead | null {
  if (d.active) {
    return { tone: 'ok', title: 'Urlaubsmodus ist an', sub: d.until ? `Endet von selbst am ${momentText(d.until)} Uhr` : 'Bis du ihn beendest' };
  }
  if (d.can_manage && d.late.length > 0) {
    return {
      tone: 'warn', title: 'Nach dem Urlaub ist noch etwas aus',
      sub: `${d.late.join(', ')}. Prüfe, ob der Router Strom hat und erreichbar ist. Home Assistant versucht es weiter.`,
    };
  }
  if (d.waking) return { tone: 'ok', title: 'Dein Netz wird wieder wie vorher', sub: 'Das dauert meist ein bis zwei Minuten.' };
  if (d.can_manage && d.last) return { tone: 'ok', title: 'Willkommen zurück', sub: 'Dein Netz ist wieder wie vor dem Urlaub.' };
  return null;
}

/** First holiday: guest networks. Later: the last choice, without what is needed by now. */
export function startChoice(d: VacationAdminData): VacationStart {
  const free = new Map(d.networks.filter(n => n.blocked === null).map(n => [n.ssid, n]));
  const ports = d.ports.filter(p => p.blocked === null);
  return {
    networks: d.set_up ? d.chosen.networks.filter(s => free.has(s)) : [...free.values()].filter(n => n.guest).map(n => n.ssid),
    ports: d.chosen.ports.filter(c => ports.some(p => samePort(p, c))),
    // one phone: that is the one meant
    notify: d.set_up ? d.chosen.notify : d.targets.length === 1 ? [d.targets[0].id] : [],
    until: d.active && d.until ? d.until.slice(0, 16) : null,
  };
}

export const samePort = (a: PortKey, b: PortKey): boolean => a.entry_id === b.entry_id && a.key === b.key;

export function networkWhy(n: VacationNetwork): string | null {
  switch (n.blocked) {
    case 'uplink': return 'Darüber ist ein Router mit deinem Netz verbunden.';
    case 'router': return 'Einer deiner Router ist damit verbunden.';
    case 'home_assistant': return 'Home Assistant selbst ist damit verbunden.';
    case 'own_device': return 'Dein Gerät nutzt es gerade. So kommst du nach der Rückkehr gleich wieder ins Netz.';
    case 'devices': {
      // 25 chips of one maker are one entry, not the whole list
      const count = new Map<string, number>();
      for (const name of n.needed) count.set(name, (count.get(name) ?? 0) + 1);
      const shown = [...count].slice(0, 4);
      const rest = n.needed.length - shown.reduce((sum, [, many]) => sum + many, 0);
      const names = shown.map(([name, many]) => (many > 1 ? `${many} × ${name}` : name)).join(', ');
      return rest > 0 ? `Hier hängen Geräte, die weiterlaufen müssen: ${names} und ${rest} weitere.` : `Hier hängen Geräte, die weiterlaufen müssen: ${names}.`;
    }
    default: return null;
  }
}

export function portWhy(p: VacationPort): string | null {
  switch (p.blocked) {
    case 'home_assistant': return 'Darüber kommst du vielleicht von unterwegs zu Home Assistant.';
    case 'certificate': return 'Darüber erneuert sich vielleicht das Zertifikat für deinen Zugang von unterwegs.';
    case 'router': return 'Führt zum Router selbst, zum Beispiel für dein VPN.';
    default: return null;
  }
}

/** Every own network off: nobody gets back in. The backend refuses it too. */
export function problemOf(d: VacationAdminData, s: VacationStart): string | null {
  const home = d.networks.filter(n => !n.guest && n.on);
  if (home.length > 0 && home.every(n => s.networks.includes(n.ssid))) return 'Ein eigenes WLAN muss an bleiben, sonst kommst du nach der Rückkehr nicht ins Netz.';
  if (s.until === '') return 'Trage ein, wann du zurück bist, oder wähle „Bis ich ihn beende“.';
  return null;
}

/** "Das ändert sich": every line is something that really happens. */
export function changes(d: VacationAdminData, s: VacationStart): string[] {
  const out = s.networks.map(ssid => `Das WLAN „${ssid}“ ist aus.`);
  for (const p of d.ports) if (s.ports.some(c => samePort(c, p))) out.push(`Die Portfreigabe „${p.name}“ ist geschlossen.`);
  if (d.auto_channel) out.push('Die automatische Kanalwahl macht Pause.');
  out.push('Der Wochenbericht schickt keinen Hinweis. Im Panel steht er weiter.');
  const news = 'neue Geräte im WLAN, längere Ausfälle von Internet oder Routern';
  const what = d.security ? `${news} und ernste Sicherheitshinweise` : news;
  const names = d.targets.filter(t => s.notify.includes(t.id)).map(t => t.name).join(', ');
  out.push(names ? `Du bekommst Nachrichten an ${names}, aber nur über Wichtiges: ${what}.` : `Wichtiges steht nur in Home Assistant, ohne Nachricht aufs Handy: ${what}.`);
  return out;
}

export function stays(d: VacationAdminData, s: VacationStart): string[] {
  const out: string[] = [];
  const on = d.networks.filter(n => n.on && !s.networks.includes(n.ssid)).map(n => n.ssid);
  if (on.length > 0) out.push(`Diese WLANs bleiben an: ${on.join(', ')}.`);
  out.push('Alles am Kabel, Home Assistant und deine Automationen laufen weiter.');
  if (d.vpn === 'running') out.push('Dein VPN bleibt an.');
  if (d.ports.some(p => !s.ports.some(c => samePort(c, p)))) out.push('Alle anderen Portfreigaben bleiben offen.');
  if (d.night_rest) out.push('Die WLAN-Nachtruhe läuft weiter wie eingestellt.');
  return out;
}

/** The one thing to check before leaving: is there a way home? */
export function accessHint(d: VacationAdminData): { tone: Tone; text: string } {
  const test = 'Schalte zur Probe am Handy kurz das WLAN aus und öffne Home Assistant.';
  if (d.vpn === 'problem' || (d.vpn === 'off' && !d.cloud && !d.external_url)) {
    return { tone: 'warn', text: `Dein VPN läuft gerade nicht. Sieh vor der Reise nach. ${test}` };
  }
  if (d.vpn === 'running' || d.cloud || d.external_url) return { tone: 'ok', text: `Ein Zugang von unterwegs ist eingerichtet. ${test}` };
  return { tone: 'warn', text: `Home Assistant kennt keinen Zugang von unterwegs. Ohne ihn siehst du dein Netz im Urlaub nicht. ${test}` };
}

const count = (n: number, one: string, many: string): string => (n === 0 ? `Keine ${many}` : n === 1 ? `1 ${one}` : `${n} ${many}`);

export function summaryLines(s: VacationSummary): string[] {
  return [
    count(s.internet, 'Internet-Ausfall', 'Internet-Ausfälle'),
    count(s.routers, 'Router-Ausfall', 'Router-Ausfälle'),
    s.devices === 1 ? '1 neues Gerät im WLAN' : s.devices === 0 ? 'Keine neuen Geräte im WLAN' : `${s.devices} neue Geräte im WLAN`,
    s.security === 1 ? '1 ernster Sicherheitshinweis' : s.security === 0 ? 'Keine ernsten Sicherheitshinweise' : `${s.security} ernste Sicherheitshinweise`,
  ];
}

export const clock = (at: number): string => new Date(at * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

export function newsText(n: VacationNews): string {
  const str = (key: string): string | null => (typeof n.data[key] === 'string' && n.data[key] ? (n.data[key] as string) : null);
  const num = (key: string): number => (typeof n.data[key] === 'number' ? (n.data[key] as number) : 0);
  switch (n.kind) {
    case 'internet': return `Das Internet war ab ${clock(num('since'))} etwa ${num('minutes')} min weg.`;
    case 'router_down': return `${str('router') ?? 'Router'} antwortet seit ${clock(num('since'))} nicht.`;
    case 'router_back': return `${str('router') ?? 'Router'} antwortet wieder, nach etwa ${num('minutes')} min.`;
    case 'all_down': return `Kein Router antwortet seit ${clock(num('since'))}.`;
    case 'all_back': return `Die Router antworten wieder, nach etwa ${num('minutes')} min.`;
    case 'new_device': return `Neues Gerät: ${str('device') ?? 'ohne Namen'}, WLAN ${str('ssid') ?? '?'} an ${str('router') ?? '?'}.`;
    case 'security': return `Sicherheit: ${str('title') ?? 'neuer Hinweis'}`;
    case 'port_gone': return `Die Portfreigabe „${str('name') ?? '?'}“ gibt es nicht mehr. Sie wurde nicht wieder geöffnet.`;
    case 'ended': return 'Urlaubsmodus beendet.';
    default: return n.kind;
  }
}
