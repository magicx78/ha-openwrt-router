/** openingsModel.ts — the open ports in words. Pure functions, no React. */

import { clientDisplayName } from '../utils/clientName';
import { countLabel } from '../utils/format';
import type { Opening, OpeningsData, OpeningsRouter, PortSwitch, Risk } from './openingsApi';

export type Tone = 'ok' | 'warn' | 'bad' | 'unknown';

export const RISK_TONE: Record<Risk, Tone> = { high: 'bad', medium: 'warn', low: 'ok' };
export const RISK_LABEL: Record<Risk, string> = { high: 'Riskant', medium: 'Prüfen', low: 'Üblich' };

interface KindText {
  /** What a stranger reaches, completes "… ist erreichbar". */
  what: string;
  why: string;
  advice: string;
}

const VPN_INSTEAD = 'Schalte die Freigabe aus und nutze von unterwegs ein VPN.';
const KEEP_CURRENT = 'Lass sie nur an, wenn du sie brauchst. Dann: Updates einspielen und ein langes, eigenes Passwort setzen.';

const KINDS: Record<string, KindText> = {
  files: { what: 'Dateien und Ordner', why: 'Solche Dienste sind für das eigene Netz gedacht und werden im Internet ständig angegriffen.', advice: VPN_INSTEAD },
  remote_desktop: { what: 'die Fernsteuerung des Bildschirms', why: 'Wer das Passwort errät, bedient das Gerät wie du selbst.', advice: VPN_INSTEAD },
  shell: { what: 'die Fernwartung per Textkonsole', why: 'Fremde probieren dort rund um die Uhr Passwörter aus.', advice: 'Schalte die Freigabe aus, wenn du sie nicht brauchst. Sonst nur Anmeldung mit Schlüssel erlauben, nicht mit Passwort.' },
  shell_plain: { what: 'eine veraltete, unverschlüsselte Fernwartung', why: 'Das Passwort geht lesbar durchs Internet.', advice: 'Schalte die Freigabe aus.' },
  admin: { what: 'eine Verwaltungsoberfläche', why: 'Darüber lässt sich das Gerät ganz übernehmen.', advice: VPN_INSTEAD },
  database: { what: 'eine Datenbank', why: 'Datenbanken sind oft schlecht geschützt und werden gezielt gesucht.', advice: VPN_INSTEAD },
  camera: { what: 'ein Kamerabild', why: 'Kameras haben oft Schwachstellen; Fremde könnten zusehen.', advice: VPN_INSTEAD },
  printer: { what: 'ein Drucker', why: 'Fremde könnten drucken oder über den Drucker weiter ins Netz kommen.', advice: 'Schalte die Freigabe aus.' },
  smart_home: { what: 'die Steuerzentrale von Smart-Home-Geräten', why: 'Fremde könnten mitlesen oder Geräte schalten.', advice: VPN_INSTEAD },
  dns: { what: 'der Namensdienst (DNS)', why: 'Offene Namensdienste werden für Angriffe auf andere missbraucht.', advice: 'Schalte die Freigabe aus.' },
  vpn_old: { what: 'ein veraltetes VPN', why: 'Seine Verschlüsselung gilt als geknackt.', advice: 'Wechsle zu WireGuard oder OpenVPN und schalte die Freigabe aus.' },
  vpn: { what: 'dein VPN-Zugang', why: 'Dafür ist die Freigabe da: Nur wer den passenden Schlüssel hat, kommt hinein.', advice: 'Nichts zu tun.' },
  web: { what: 'eine Webseite', why: 'Jeder kann die Anmeldeseite öffnen. Sicher ist sie nur mit aktueller Software und gutem Passwort.', advice: KEEP_CURRENT },
  web_plain: { what: 'eine Webseite, vermutlich unverschlüsselt', why: 'Passwörter können unterwegs mitgelesen werden.', advice: 'Stell auf eine verschlüsselte Adresse (https) um oder schalte die Freigabe aus.' },
  home_assistant: { what: 'Home Assistant', why: 'Jeder kann die Anmeldeseite öffnen.', advice: 'Nur mit https und Anmeldung in zwei Schritten. Einfacher geht es über Home Assistant Cloud oder ein VPN.' },
  mail: { what: 'ein Mailserver', why: 'Mailserver werden ständig angegriffen.', advice: KEEP_CURRENT },
  media: { what: 'ein Medienserver', why: 'Jeder kann die Anmeldeseite öffnen.', advice: KEEP_CURRENT },
};

const UNKNOWN_SERVICE: KindText = {
  what: 'ein Dienst, den das Panel nicht kennt',
  why: 'Was dahinter läuft, lässt sich am Port nicht erkennen.',
  advice: 'Weißt du, wofür die Freigabe ist? Wenn nicht, schalte sie aus.',
};
const SELF_OPENED: KindText = {
  what: 'ein Zugang, den das Gerät selbst geöffnet hat',
  why: 'Das ist bei Spielkonsolen, Telefonie und Tauschprogrammen üblich.',
  advice: 'Nichts zu tun, wenn du das Gerät kennst.',
};

export function kindText(o: Opening): KindText {
  if (o.reasons.includes('all_ports')) {
    if (o.target === 'router') {
      return { what: 'alles auf dem Router', why: 'Der Router weist Anfragen aus dem Internet nicht ab. Fremde sehen auch seine Anmeldeseite.', advice: 'Das sollte sofort zu: Eingehende Verbindungen aus dem Internet am Router ablehnen.' };
    }
    if (o.target === 'network') {
      return { what: 'das ganze Heimnetz', why: 'Der Router lässt Anfragen aus dem Internet zu deinen Geräten durch.', advice: 'Das sollte sofort zu: Weiterleitung aus dem Internet ins Heimnetz ausschalten.' };
    }
    return { what: 'alles auf diesem Gerät', why: 'Der Router schützt es gar nicht mehr.', advice: 'Gib nur die Ports frei, die wirklich nötig sind.' };
  }
  if (o.reasons.includes('router_admin')) {
    return { what: 'die Verwaltung des Routers', why: 'Wer dort hineinkommt, kontrolliert dein ganzes Netz.', advice: VPN_INSTEAD };
  }
  if (o.service) return KINDS[o.service.kind] ?? UNKNOWN_SERVICE;
  return o.origin === 'upnp' ? SELF_OPENED : UNKNOWN_SERVICE;
}

/** Who is reachable: the device's name, else its address. */
export function targetName(o: Opening): string {
  if (o.target === 'router') return 'Der Router selbst';
  if (o.target === 'network') return 'Alle Geräte im Heimnetz';
  const d = o.device;
  if (!d) return o.ip ? `Gerät ${o.ip}` : 'Unbekanntes Gerät';
  return clientDisplayName({
    mac: d.mac, haName: d.ha_name ?? undefined, hostname: d.hostname ?? undefined, manufacturer: d.manufacturer ?? undefined,
  });
}

/** One sentence: what is behind the door. */
export function whatText(o: Opening): string {
  const guess = o.service !== null && !o.reasons.includes('all_ports');
  const { what } = kindText(o);
  const text = guess ? `Vermutlich ${what} (${o.service!.name})` : what.charAt(0).toUpperCase() + what.slice(1);
  return o.sources.length > 0 ? `${text}, nur für bestimmte Absender` : text;
}

export function whyText(o: Opening): string {
  const why = kindText(o).why;
  return o.sources.length > 0 ? `${why} Weil nur bestimmte Absender hineindürfen, ist das Risiko kleiner.` : why;
}

export function allOpenings(data: OpeningsData): Opening[] {
  return data.routers.flatMap(r => r.openings);
}

const STATE_TEXT: Record<Exclude<OpeningsRouter['state'], 'ok'>, string> = {
  unreachable: 'Der Router antwortet Home Assistant gerade nicht.',
  unreadable: 'Home Assistant darf die Firewall-Einstellungen des Routers nicht lesen.',
  no_internet_zone: 'In der Firewall des Routers ist kein Bereich für das Internet zu finden.',
  no_firewall: 'Auf dem Router ist keine Firewall eingerichtet, die das Panel kennt.',
};

export function stateText(router: OpeningsRouter): string | null {
  return router.state === 'ok' ? null : STATE_TEXT[router.state];
}

export interface Head { tone: Tone; title: string; sub: string }

/** The answer on top; "nothing open" only when everything could be read. */
export function openingsHead(data: OpeningsData): Head {
  const open = allOpenings(data);
  const count = (risk: Risk) => open.filter(o => o.risk === risk).length;
  const [high, medium] = [count('high'), count('medium')];
  const unread = data.routers.find(r => r.state !== 'ok');
  if (high > 0) {
    return {
      tone: 'bad',
      title: high === 1 ? 'Ein Zugang aus dem Internet ist riskant' : `${high} Zugänge aus dem Internet sind riskant`,
      sub: 'Sieh dir die rot markierten Einträge an.',
    };
  }
  if (medium > 0) {
    return {
      tone: 'warn',
      title: medium === 1 ? 'Einen Zugang aus dem Internet solltest du prüfen' : `${medium} Zugänge aus dem Internet solltest du prüfen`,
      sub: 'Sie können gewollt sein. Entscheide, ob du sie noch brauchst.',
    };
  }
  if (data.routers.length === 0) {
    return { tone: 'unknown', title: 'Nicht bekannt', sub: 'Unter den eingerichteten Routern ist keiner mit Internet-Anschluss zu erkennen.' };
  }
  if (unread) return { tone: 'unknown', title: 'Nicht bekannt', sub: stateText(unread) ?? '' };
  if (data.routers.some(r => r.upnp && !r.upnp.readable)) {
    return { tone: 'unknown', title: 'Nur teilweise bekannt', sub: 'Geräte dürfen Zugänge selbst öffnen, und diese Liste ist nicht lesbar.' };
  }
  if (open.length > 0) {
    return {
      tone: 'ok',
      title: `${countLabel(open.length, 'Zugang', 'Zugänge')} aus dem Internet, ${open.length === 1 ? 'nicht auffällig' : 'keiner auffällig'}`,
      sub: 'Du musst nichts tun.',
    };
  }
  return { tone: 'ok', title: 'Keine Freigabe eingerichtet', sub: 'Der Router lässt von sich aus niemanden aus dem Internet in dein Heimnetz.' };
}

/** What limits the answer, in plain words. */
export function openingsNotes(data: OpeningsData): string[] {
  const notes = new Set<string>();
  for (const r of data.routers) {
    // the headline shows this only while nothing worse is open
    const state = stateText(r);
    if (state && openingsHead(data).sub !== state) notes.add(`${r.name}: ${state}`);
    if (r.upstream === 'router') {
      notes.add('Vor deinem Router steht noch ein Gerät, zum Beispiel die Box des Anbieters. Was dort freigegeben ist, sieht das Panel nicht. Zugänge über IPv4 gehen nur, wenn auch dieses Gerät sie weiterleitet.');
    }
    if (r.upstream === 'cgnat') {
      notes.add('Dein Anbieter teilt sich eine Internet-Adresse auf mehrere Kunden auf. Zugänge über IPv4 funktionieren dann meist gar nicht.');
    }
    if (r.upnp?.state === 'on') {
      notes.add(r.upnp.secure
        ? 'Geräte im Heimnetz dürfen sich selbst Zugänge öffnen (UPnP).'
        : 'Geräte im Heimnetz dürfen Zugänge öffnen, sogar für andere Geräte (UPnP ohne sicheren Modus). Besser den sicheren Modus einschalten.');
      if (!r.upnp.readable && openingsHead(data).tone !== 'unknown') notes.add('Welche Zugänge Geräte selbst geöffnet haben, ist nicht lesbar.');
    }
    if ((r.includes?.length ?? 0) > 0) notes.add('Auf dem Router gibt es eigene Firewall-Skripte. Was sie öffnen, sieht das Panel nicht.');
  }
  return [...notes];
}

export interface PortLine {
  id: string;
  name: string;
  /** null = the router has a switch for it that the kept list does not know yet. */
  opening: Opening | null;
  on: boolean;
  control: PortSwitch | null;
}

const RANK: Record<Risk, number> = { high: 0, medium: 1, low: 2 };

/** Every port forward of a router once, on or off, with its switch. The order does not depend on on or off. */
export function portLines(router: OpeningsRouter): PortLine[] {
  const switches = new Map((router.switches ?? []).map(s => [s.key, s]));
  const line = (opening: Opening, on: boolean): PortLine => {
    const control = (opening.key && switches.get(opening.key)) || null;
    if (control) switches.delete(control.key);
    return { id: opening.id, name: opening.name || control?.name || '', opening, on: control?.enabled ?? on, control };
  };
  const lines = [...router.openings.map(o => line(o, true)), ...(router.closed ?? []).map(o => line(o, false))];
  lines.push(...[...switches.values()].map(s => ({ id: `switch:${s.key}`, name: s.name, opening: null, on: s.enabled, control: s })));
  const rank = (l: PortLine) => (l.opening ? RANK[l.opening.risk] : 3);
  const port = (l: PortLine) => parseInt(l.opening?.outside_ports ?? '', 10) || 0;
  return lines.sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name) || port(a) - port(b));
}

// ── Expert ──────────────────────────────────────────────────────────────────

export const ORIGIN_LABEL: Record<Opening['origin'], string> = {
  redirect: 'Portweiterleitung',
  rule: 'Regel',
  zone: 'Zonenregel (input)',
  defaults: 'Vorgabe (forward)',
  forwarding: 'Zonenweiterleitung',
  upnp: 'UPnP / NAT-PMP',
};

const REASON_LABEL: Record<string, string> = {
  all_ports: 'alle Ports',
  many_ports: 'großer Portbereich',
  router_admin: 'Verwaltung des Routers',
  whole_network: 'gilt für alle Geräte',
  unknown_service: 'Dienst unbekannt',
  self_opened: 'vom Gerät selbst geöffnet',
  restricted: 'nur bestimmte Absender',
};

const CONDITION_LABEL: Record<string, string> = {
  mac: 'MAC des Absenders',
  ipset: 'IP-Set',
  source_port: 'Quellport',
  outside_address: 'bestimmte Außenadresse',
  mark: 'Markierung',
  limit: 'Ratenlimit',
  time: 'Zeitplan',
};

export function reasonText(o: Opening): string {
  const parts: string[] = [];
  if (o.service && o.risk === 'high' && !o.reasons.includes('router_admin')) parts.push('Dienst gehört nicht ins Internet');
  parts.push(...o.reasons.filter(r => r in REASON_LABEL).map(r => REASON_LABEL[r]));
  const extra = o.conditions.map(c => CONDITION_LABEL[c] ?? c);
  if (extra.length > 0) parts.push(`Bedingung: ${extra.join(', ')}`);
  if (o.expires_s !== null && o.expires_s > 0) parts.push(`endet in ${Math.max(1, Math.round(o.expires_s / 60))} min`);
  return parts.join('; ') || '—';
}

export function protocolText(o: Opening): string {
  return o.protocols.includes('all') ? 'alle' : o.protocols.map(p => p.toUpperCase()).join(', ');
}

const PORTLESS = new Set(['gre', 'esp', 'ah']);

export function portText(ports: string | null, o: Opening): string {
  if (ports !== null) return ports;
  return o.protocols.every(p => PORTLESS.has(p)) ? '—' : 'alle';
}

export const FAMILY_LABEL: Record<Opening['family'], string> = { ipv4: 'IPv4', ipv6: 'IPv6', any: 'IPv4 + IPv6' };

export const UPSTREAM_LABEL: Record<NonNullable<OpeningsRouter['upstream']>, string> = {
  none: 'öffentliche IPv4-Adresse',
  router: 'private IPv4-Adresse, hinter einem weiteren Router',
  cgnat: 'geteilte IPv4-Adresse des Anbieters (CGNAT)',
  unknown: 'IPv4-Adresse unbekannt',
};

export function upnpText(router: OpeningsRouter): string {
  const u = router.upnp;
  if (!u) return 'unbekannt';
  if (u.state === 'absent') return 'nicht installiert';
  if (u.state === 'off') return 'aus';
  return `an, ${u.secure ? 'sicherer Modus' : 'ohne sicheren Modus'}${u.readable ? '' : ', Liste nicht lesbar'}`;
}

export interface FactText { value: string; note?: string; good?: boolean }

/** The address strangers use, and what the device in front means for port forwards. */
export function addressFact(router: OpeningsRouter): FactText {
  const known = router.internet_address;
  const note = {
    none: '',
    router: 'Davor steht noch ein Router. Eine Freigabe geht nur, wenn sie auch dort eingetragen ist.',
    cgnat: 'Dein Anbieter teilt diese Adresse auf mehrere Kunden auf. Freigaben über IPv4 gehen so meist nicht.',
    unknown: '',
  }[router.upstream ?? 'unknown'];
  if (!known) return { value: UPSTREAM_LABEL[router.upstream ?? 'unknown'], note };
  return { value: known.ip, note: [note, `Geprüft am ${readAtText(known.checked_at)} Uhr.`].filter(Boolean).join(' ') };
}

export function ipv6Fact(router: OpeningsRouter): FactText {
  switch (router.ipv6_state) {
    case 'on': return { value: 'ja', note: 'Auch deine Geräte bekommen Adressen. Freigaben für IPv6 brauchen eine eigene Regel.' };
    case 'router_only': return { value: 'nur für den Router', note: 'Deine Geräte bekommen keine Adressen: Das Gerät davor oder der Anbieter gibt keinen Adressbereich (Präfix) weiter.' };
    case 'no_answer': return {
      value: 'nein',
      note: router.upstream === 'router'
        ? 'Dein Router fragt danach, bekommt aber nichts. Willst du IPv6, schalte es am Router davor ein, samt Weitergabe ans Heimnetz. Für IPv4-Freigaben brauchst du es nicht.'
        : 'Dein Router fragt danach, bekommt aber nichts. Vielleicht bietet dein Anbieter es nicht an. Für IPv4-Freigaben brauchst du es nicht.',
    };
    case 'not_set': return { value: 'nicht eingerichtet', note: 'Auf dem Router ist keine Internet-Schnittstelle für IPv6 an (sonst meist „wan6“). Für IPv4-Freigaben brauchst du sie nicht.' };
    case 'off': return { value: 'nein', note: 'Für IPv4-Freigaben brauchst du es nicht.' };
    default: return { value: router.ipv6 ? 'ja' : 'nicht bekannt' };
  }
}

export function upnpFact(router: OpeningsRouter): FactText {
  const value = upnpText(router);
  const u = router.upnp;
  if (!u) return { value };
  if (u.state !== 'on') return { value, good: true, note: 'Gut so: Kein Gerät kann von selbst Ports öffnen.' };
  return {
    value,
    note: u.secure
      ? 'Geräte öffnen sich selbst Ports, zum Beispiel Spielkonsolen. Sie stehen oben in der Liste.'
      : 'Geräte öffnen Ports, auch für andere Geräte. Schalte am Router den sicheren Modus ein.',
  };
}

export function readAtText(seconds: number): string {
  return new Date(seconds * 1000).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

export function openingsError(status: number | null): string {
  if (status === 403) return 'Die Liste der Freigaben dürfen nur Administratoren sehen.';
  if (status === 404) return 'Die Liste der Freigaben gibt es erst nach einem Neustart von Home Assistant.';
  return 'Die Freigaben lassen sich gerade nicht laden.';
}
