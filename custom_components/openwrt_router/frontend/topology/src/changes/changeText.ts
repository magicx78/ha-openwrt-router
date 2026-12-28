/**
 * changeText.ts — one change in plain words. A new kind of change needs an
 * entry in changeTitle and, if taking it back has a price, in undoQuestion.
 * Pure functions, tested in changes.test.mjs.
 */

import type { ChangeRow } from './changeApi';

const quoted = (name: string) => `„${name}“`;
const text = (value: unknown) => (typeof value === 'string' || typeof value === 'number' ? String(value) : '?');

const BAND: Record<string, string> = { '2.4g': '2,4 GHz', '5g': '5 GHz', '6g': '6 GHz' };

export function bandsText(bands: string[]): string {
  return bands.map(b => BAND[b] ?? '').filter(Boolean).join(', ');
}

const field = (value: unknown, key: string): string | null => {
  const found = typeof value === 'object' && value !== null ? (value as Record<string, unknown>)[key] : null;
  return typeof found === 'string' ? found : null;
};
/** dhcp.range: does the router hand out addresses with this value? */
const serves = (value: unknown) => value !== null && field(value, 'ignore') !== '1' && field(value, 'dhcpv4') !== 'disabled';

function fixedTitle(r: ChangeRow): string {
  const ip = field(r.after, 'ip');
  if (!ip) return `${quoted(r.name)} hat keine feste Adresse mehr`;
  return field(r.before, 'ip') ? `Feste Adresse von ${quoted(r.name)} geändert: ${ip}` : `${quoted(r.name)} bekommt immer die Adresse ${ip}`;
}

function rangeTitle(r: ChangeRow): string {
  if (serves(r.before) !== serves(r.after)) {
    return serves(r.after) ? `Router verteilt Adressen im Netz ${quoted(r.name)}` : `Router verteilt keine Adressen mehr im Netz ${quoted(r.name)}`;
  }
  return `Adressvergabe im Netz ${quoted(r.name)} geändert`;
}

/** What was done. */
export function changeTitle(r: ChangeRow): string {
  const on = r.after === true;
  switch (r.kind) {
    case 'wifi': return on ? `WLAN ${quoted(r.name)} eingeschaltet` : `WLAN ${quoted(r.name)} ausgeschaltet`;
    case 'service': return on ? `Dienst ${quoted(r.name)} gestartet` : `Dienst ${quoted(r.name)} gestoppt`;
    case 'tunnel':
    case 'ddns': return on ? `${r.name} eingeschaltet` : `${r.name} ausgeschaltet`;
    case 'vpn.access': return on ? `VPN-Zugang ${quoted(r.name)} eingeschaltet` : `VPN-Zugang ${quoted(r.name)} ausgeschaltet`;
    case 'port': return on ? `Portfreigabe ${quoted(r.name)} geöffnet` : `Portfreigabe ${quoted(r.name)} geschlossen`;
    case 'port.rule':
      if (r.before === null) return `Portfreigabe ${quoted(r.name)} angelegt`;
      return r.after === null ? `Portfreigabe ${quoted(r.name)} gelöscht` : `Portfreigabe ${quoted(r.name)} geändert`;
    case 'internet': return on ? `Internet für ${quoted(r.name)} wieder freigegeben` : `Internet für ${quoted(r.name)} pausiert`;
    case 'vpn.device': return r.after === null ? `${quoted(r.name)} aus dem VPN entfernt` : `${quoted(r.name)} ins VPN geholt`;
    case 'wifi.channel': return `WLAN-Kanal von ${text(r.before)} auf ${text(r.after)} gestellt`;
    case 'wifi.width': return `WLAN-Kanalbreite von ${text(r.before)} auf ${text(r.after)} MHz gestellt`;
    case 'dhcp.fixed': return fixedTitle(r);
    case 'dhcp.range': return rangeTitle(r);
    case 'wifi.password': return `Passwort des WLANs ${quoted(r.name)} geändert`;
    case 'wifi.reload': return 'WLAN neu gestartet';
    case 'service.restart': return `Dienst ${quoted(r.name)} neu gestartet`;
    case 'router.reboot': return 'Router neu gestartet';
    case 'router.firmware': return `OpenWrt von ${text(r.before)} auf ${text(r.after)} gebracht`;
    case 'router.owut': return 'Hilfsprogramm für Router-Updates installiert';
    case 'router.replace': return 'Router ersetzt';
    case 'firewall.rule': {
      if (!r.name) return 'Firewall geändert';
      return r.detail.undo === true ? `Firewall zurückgestellt: ${r.name}` : `Firewall: ${r.name}`;
    }
    case 'internet_pause.install': return 'Internet-Pause auf dem Router eingerichtet';
    case 'internet_pause.remove': return 'Internet-Pause vom Router entfernt';
    default:
      if (!r.name) return 'Einstellung am Router geändert';
      if (r.before === null && r.after !== null) return `${quoted(r.name)} angelegt`;
      if (r.before !== null && r.after === null) return `${quoted(r.name)} gelöscht`;
      return `${quoted(r.name)} geändert`;
  }
}

/** Where, on how many routers. */
export function whereText(r: ChangeRow): string {
  return [r.routers.join(', '), bandsText(r.bands)].filter(Boolean).join(' · ');
}

/** Who or what did it. */
export function whoText(r: ChangeRow): string {
  switch (r.origin) {
    case 'user': return r.user ?? 'ein Benutzer';
    case 'automation': return 'eine Automation';
    case 'night_rest': return 'die WLAN-Nachtruhe';
    case 'tuning': return 'die automatische Kanalwahl';
    default: return 'Home Assistant';
  }
}

/** What held before, in one word; '' when there is nothing simple to say. */
export function beforeText(r: ChangeRow): string {
  if (r.status === 'final') return '';
  if (r.kind === 'firewall.rule') return ''; // a fingerprint says nothing
  if (r.kind === 'port') return r.before === true ? 'offen' : 'geschlossen';
  if (r.kind === 'dhcp.fixed') return field(r.before, 'ip') ?? 'keine feste Adresse';
  if (r.kind === 'dhcp.range') return serves(r.before) === serves(r.after) ? '' : serves(r.before) ? 'an' : 'aus';
  if (r.before === true) return 'an';
  if (r.before === false) return 'aus';
  if (r.before === null) return 'gab es nicht';
  if (r.kind === 'wifi.channel') return `Kanal ${text(r.before)}`;
  if (r.kind === 'wifi.width') return `${text(r.before)} MHz`;
  return typeof r.before === 'string' || typeof r.before === 'number' ? String(r.before) : '';
}

export function clock(ts: number): string {
  return new Date(ts * 1000).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
}

/** Why there is no button; '' with a button. */
export function statusText(r: ChangeRow): string {
  switch (r.status) {
    case 'undoable': return '';
    case 'back':
      if (!r.ok) return 'Hat nicht geklappt, es gilt weiter der alte Stand';
      return r.undone_at !== null ? `Zurückgenommen um ${clock(r.undone_at)} Uhr` : 'Es ist schon wieder wie vorher';
    case 'superseded': return 'Danach noch einmal geändert';
    case 'changed': return 'Inzwischen anders eingestellt';
    case 'offline': return 'Der Router antwortet gerade nicht';
    case 'unknown': return 'Gerade ist nicht bekannt, was am Router gilt';
    default: return finalText(r);
  }
}

function finalText(r: ChangeRow): string {
  switch (r.kind) {
    case 'wifi.password': return 'Lässt sich nicht zurücknehmen, weil das alte Passwort nicht gespeichert wird. Du kannst es unter „WLAN-Passwort“ neu setzen.';
    case 'vpn.device': return 'Lässt sich nicht zurücknehmen, weil der Schlüssel nicht gespeichert wird. Hole das Gerät einfach neu ins VPN.';
    case 'router.firmware': return 'Lässt sich hier nicht zurücknehmen. Eine ältere Version geht nur von Hand am Router.';
    case 'firewall.rule': return 'Lässt sich nicht zurücknehmen, weil der alte Stand der Firewall nicht vollständig gelesen werden konnte.';
    case 'router.replace': return 'Zurücknehmen geht unter „Router ersetzen“.';
    case 'internet_pause.install': return 'Entfernen geht in den Einstellungen des Routers unter „Internet-Pause“.';
    case 'wifi.reload':
    case 'service.restart':
    case 'router.reboot': return 'Ein Neustart ändert keine Einstellung';
    default: return 'Lässt sich nicht zurücknehmen';
  }
}

/** What happens when it is taken back; asked before a price is paid. */
export function undoQuestion(r: ChangeRow): string {
  const on = r.before === true;
  switch (r.kind) {
    case 'wifi': return `Das WLAN ${quoted(r.name)} geht wieder aus. Alle Geräte darin verlieren die Verbindung, vielleicht auch dieses hier.`;
    case 'service': return `Der Dienst ${quoted(r.name)} wird wieder gestoppt.`;
    case 'tunnel': return on
      ? `${r.name} geht wieder an. Danach kommen deine Geräte von unterwegs wieder ins Heimnetz.`
      : `${r.name} geht wieder aus. Wer von unterwegs verbunden ist, fliegt raus, vielleicht auch du.`;
    case 'vpn.access': return on
      ? `${quoted(r.name)} kommt danach wieder ins VPN.`
      : `${quoted(r.name)} kommt danach nicht mehr ins VPN. Ist es der Weg zu einem zweiten Standort, ist der getrennt.`;
    case 'ddns': return `${r.name} geht wieder aus. Von unterwegs findest du dein Netz dann bald nicht mehr.`;
    case 'port': return `${quoted(r.name)} ist danach wieder aus dem Internet erreichbar.`;
    case 'port.rule':
      if (r.before === null) return `Die Portfreigabe ${quoted(r.name)} wird wieder gelöscht. Von außen ist dieser Weg dann zu.`;
      return r.after === null
        ? `Die Portfreigabe ${quoted(r.name)} wird wieder angelegt. War sie offen, ist das Gerät danach wieder aus dem Internet erreichbar. War ihre Zeit schon um, bleibt sie zu.`
        : `Für die Portfreigabe ${quoted(r.name)} gelten danach wieder die alten Ports und das alte Gerät.`;
    case 'internet': return `${quoted(r.name)} hat danach wieder kein Internet.`;
    case 'vpn.device': return `${quoted(r.name)} kommt danach nicht mehr ins VPN.`;
    case 'dhcp.fixed': {
      const ip = field(r.before, 'ip');
      return ip ? `${quoted(r.name)} bekommt danach wieder die Adresse ${ip}.` : `Die Adresse von ${quoted(r.name)} kann sich danach wieder ändern.`;
    }
    case 'dhcp.range': return `Für die Adressen im Netz ${quoted(r.name)} gilt danach wieder die alte Einstellung. Neue Seiten öffnen sich dabei kurz langsamer.`;
    case 'firewall.rule': return 'Danach gelten wieder die Firewall-Regeln von davor. Home Assistant prüft, ob alle Router noch antworten. Wenn nicht, bleibt es, wie es ist.';
    case 'wifi.channel':
    case 'wifi.width': return 'Das WLAN ist dabei kurz weg. Ist die automatische Kanalwahl an, kann sie es nachts wieder ändern.';
    default:
      if (r.before === null) return `${quoted(r.name)} wird wieder gelöscht.`;
      if (r.after === null) return `${quoted(r.name)} wird wieder angelegt und gilt sofort.`;
      return `Für ${quoted(r.name)} gilt danach wieder die alte Einstellung.`;
  }
}

/** Changes that a routine makes every day. */
export function isRoutine(r: ChangeRow): boolean {
  return r.origin === 'night_rest' || r.origin === 'tuning';
}

/** Day headings: today, yesterday, then the date. */
export function dayText(ts: number, now: number): string {
  const day = (ms: number) => { const d = new Date(ms); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
  const days = Math.round((day(now) - day(ts * 1000)) / 86_400_000);
  if (days <= 0) return 'Heute';
  if (days === 1) return 'Gestern';
  return new Date(ts * 1000).toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long' });
}

/** The rows of "Einfach": no routine, and a way back shows at its change. */
export function simpleRows(rows: ChangeRow[]): ChangeRow[] {
  const known = new Set(rows.map(r => r.id));
  return rows.filter(r => !isRoutine(r) && !(r.undo_of !== null && known.has(r.undo_of)));
}
