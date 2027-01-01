/**
 * vpnModel.ts — the VPN in words. Pure logic, no React.
 *
 * "Not connected" is no fault: a phone connects only while it is on the way.
 * The router cannot tell a phone at home from a broken line, so the panel
 * says who is connected and never claims that somebody is missing.
 */

import { TopologyFetchError } from '../api';
import { NOT_STORED_TEXT, UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';
import type { Ddns, DdnsEntry, VpnData, VpnPeer, VpnRouter, VpnStatus, VpnTunnel } from './vpnApi';
import { countLabel } from '../utils/format';

export type VpnTone = 'ok' | 'warn' | 'unknown';

export interface VpnHead {
  tone: VpnTone;
  title: string;
  /** Who is connected. */
  names: string;
  advice: string;
}

export const allTunnels = (data: VpnData): Array<{ router: VpnRouter; tunnel: VpnTunnel }> =>
  data.routers.flatMap(router => router.tunnels.map(tunnel => ({ router, tunnel })));

/** The name on the router; else the position, for administrators with the start of the public key. */
export function peerName(peer: VpnPeer, index: number): string {
  return peer.name ?? `Ohne Namen ${index + 1}${peer.key_hint ? ` (${peer.key_hint}…)` : ''}`;
}

const STATUS_TEXT: Record<Exclude<VpnStatus, 'ok'>, string> = {
  missing: 'Auf dem Router fehlt das Paket „luci-proto-wireguard“. Ohne es verrät er nicht, wer verbunden ist.',
  denied: 'Der Zugang von Home Assistant darf den VPN-Status auf diesem Router nicht lesen.',
  unreachable: 'Der Router antwortet Home Assistant gerade nicht.',
  failed: 'Der Router hat die Frage nach dem VPN nicht beantwortet. Beim nächsten Mal klappt es oft wieder.',
};

/** Why the peers of a tunnel are not known; null when they are. */
export function unknownText(tunnel: VpnTunnel): string | null {
  if (tunnel.peers !== null) return null;
  return tunnel.status === 'ok' ? 'Der Router nennt zu diesem Tunnel keine Gegenstellen.' : STATUS_TEXT[tunnel.status];
}

const FIRST_NAMES = 4;

function namesText(names: string[]): string {
  const rest = names.length - FIRST_NAMES;
  return rest > 0 ? `${names.slice(0, FIRST_NAMES).join(', ')} und ${rest} weitere` : names.join(', ');
}

/** The one sentence of a tunnel in "Einfach". */
export function tunnelHead(tunnel: VpnTunnel): VpnHead {
  if (tunnel.up === false && !tunnel.problem) {
    return { tone: 'unknown', title: 'Das VPN ist ausgeschaltet', names: '', advice: 'Von unterwegs kommt so niemand über das VPN in dein Netz.' };
  }
  if (tunnel.up === false) {
    return {
      tone: 'warn',
      title: 'Das VPN läuft nicht',
      names: '',
      advice: 'Es ist eingeschaltet, startet aber nicht. Wenn du es brauchst, frage den Administrator.',
    };
  }
  const why = unknownText(tunnel);
  if (tunnel.up === null) {
    return { tone: 'unknown', title: 'Unbekannt, ob das VPN läuft', names: '', advice: why ?? '' };
  }
  if (tunnel.peers === null) {
    return { tone: 'unknown', title: 'Das VPN ist eingeschaltet', names: '', advice: `Wer verbunden ist, ist nicht bekannt. ${why}` };
  }
  if (tunnel.peers.length === 0) {
    return { tone: 'unknown', title: 'Das VPN ist eingeschaltet', names: '', advice: 'Es ist noch kein Gerät dafür eingerichtet.' };
  }
  const named = tunnel.peers.map((peer, i) => ({ peer, name: peerName(peer, i) }));
  const on = named.filter(p => p.peer.connected).map(p => p.name);
  const unclear = named.filter(p => p.peer.connected === null).length;
  const note = unclear ? ` Bei ${countLabel(unclear, 'Gegenstelle', 'Gegenstellen')} ist es nicht bekannt.` : '';
  if (on.length === 0) {
    return unclear === named.length
      ? { tone: 'unknown', title: 'Das VPN ist eingeschaltet', names: '', advice: 'Der Router sagt gerade nicht, wer verbunden ist.' }
      : {
        tone: 'ok',
        title: 'Das VPN ist bereit, gerade ist niemand verbunden',
        names: '',
        advice: `Das ist normal, solange niemand das VPN benutzt.${note}`,
      };
  }
  return {
    tone: 'ok',
    title: `Das VPN steht, ${on.length === 1 ? 'eine Verbindung' : `${on.length} Verbindungen`}`,
    names: `Verbunden: ${namesText(on)}`,
    advice: note.trim(),
  };
}

/** Title of a tunnel among several; the router's name only when it is needed. */
export function tunnelTitle(data: VpnData, router: VpnRouter, tunnel: VpnTunnel): string {
  return data.routers.filter(r => r.tunnels.length).length > 1 ? `${tunnel.name} auf ${router.name}` : tunnel.name;
}

export function stateText(peer: VpnPeer): string {
  if (peer.connected === null) return 'unbekannt';
  return peer.connected ? 'verbunden' : 'nicht verbunden';
}

/** "vor 40 Sek.", "vor 5 Min.", "vor 3 Std.", "vor 2 Tagen", "noch nie", "unbekannt". */
export function lastText(peer: VpnPeer, checkedAt: number): string {
  if (peer.never) return 'noch nie seit dem Start';
  if (peer.last_handshake === null) return 'unbekannt';
  return agoText(peer.last_handshake, checkedAt);
}

export function agoText(at: number, now: number): string {
  const s = Math.max(0, now - at);
  if (s < 60) return `vor ${Math.round(s)} Sek.`;
  if (s < 3600) return `vor ${Math.floor(s / 60)} Min.`;
  if (s < 86_400) return `vor ${Math.floor(s / 3600)} Std.`;
  return `vor ${countLabel(Math.floor(s / 86_400), 'Tag', 'Tagen')}`;
}

// ── DynDNS (DuckDNS) ────────────────────────────────────────────────────────

const DDNS_REASON: Record<string, string> = {
  crashed: 'Das Programm dafür hat sich auf dem Router beendet.',
  never_accepted: 'Seit dem Start des Routers hat der Anbieter keine Adresse angenommen. Oft stimmt der Name oder das Token nicht.',
  overdue: 'Die regelmäßige Meldung an den Anbieter ist ausgeblieben.',
  wrong_address: 'Dein Internet-Name zeigt auf eine andere Adresse als die deines Anschlusses. Von unterwegs kommst du so nicht nach Hause.',
  private_address: 'Der Router meldet eine Adresse aus dem Heimnetz, weil noch ein Router davor steht. Beim DynDNS-Eintrag in LuCI unter „IP address source“ die Einstellung „URL“ wählen.',
  transfer_failed: 'Die letzte Meldung an den Anbieter ist fehlgeschlagen. Beim nächsten Mal klappt es oft wieder.',
};

export const ddnsReason = (reason: string | null): string => (reason && DDNS_REASON[reason]) || 'Der Router nennt keinen Grund.';

export const DDNS_STATE: Record<string, string> = { running: 'läuft', problem: 'gestört', off: 'ausgeschaltet' };

/** The one sentence about the DDNS service in "Einfach". */
export function ddnsHead(ddns: Ddns): VpnHead {
  const off = ddns.entries.filter(e => e.state === 'off');
  const bad = ddns.entries.filter(e => e.state === 'problem');
  switch (ddns.state) {
    case 'running':
      return {
        tone: 'ok', title: `${ddns.name} läuft`,
        names: off.length ? `Ausgeschaltet: ${namesText(off.map(e => e.name ?? 'ohne Namen'))}` : '',
        advice: ddns.entries.every(e => e.address_ok || e.state === 'off')
          ? 'Geprüft: Dein Internet-Name zeigt auf deinen Anschluss.'
          : 'Der Router meldet deine Internet-Adresse an den Anbieter, auch wenn sie sich ändert.',
      };
    case 'problem':
      return {
        tone: 'warn',
        title: `${ddns.name} ist gestört`,
        names: ddns.entries.length > 1 ? `Betroffen: ${namesText(bad.map(e => e.name ?? 'ohne Namen'))}` : '',
        advice: ddnsReason(ddns.reason),
      };
    case 'off':
      return { tone: 'unknown', title: `${ddns.name} ist ausgeschaltet`, names: '', advice: 'Ändert sich die Adresse deines Anschlusses, stimmt dein Internet-Name nicht mehr.' };
    default:
      return { tone: 'unknown', title: `Unbekannt, ob ${ddns.name} läuft`, names: '', advice: 'Der Router antwortet Home Assistant gerade nicht.' };
  }
}

export const allDdns = (data: VpnData): Array<{ router: VpnRouter; ddns: Ddns }> =>
  data.routers.flatMap(router => (router.ddns ? [{ router, ddns: router.ddns }] : []));

/** Buttons for single entries: only where one is not the same as all. */
export const singleEntries = (ddns: Ddns): boolean =>
  ddns.entries.some(e => e.switch) && (ddns.entries.length > 1 || ddns.entries.some(e => !e.enabled));

export const addressText = (entry: DdnsEntry): string => (entry.address_ok == null ? 'nicht geprüft' : entry.address_ok ? 'ja' : 'nein');

export const ddnsStateText = (entry: DdnsEntry): string => (entry.state === null ? 'unbekannt' : DDNS_STATE[entry.state]);

// ── What a press does ───────────────────────────────────────────────────────

export const VPN_OFF = 'Geräte unterwegs kommen dann nicht mehr über das VPN in dein Netz. Nach einem Neustart des Routers ist es wieder an.';
export const VPN_ON = 'Das VPN startet auf dem Router. Deine eingerichteten Geräte können sich dann wieder verbinden.';
export const DDNS_OFF = 'Ändert sich die Adresse deines Anschlusses, stimmt dein Internet-Name nicht mehr. Nach einem Neustart des Routers, oder wenn er sich neu mit dem Internet verbindet, ist der Dienst wieder an.';
export const DDNS_ALL_OFF = 'Das gilt für alle Einträge. Ändert sich die Adresse deines Anschlusses, stimmen deine Internet-Namen nicht mehr. Nach einem Neustart des Routers, oder wenn er sich neu mit dem Internet verbindet, laufen die eingeschalteten Einträge wieder.';
export const DDNS_ALL_ON = 'Der Router meldet deine Internet-Adresse dann wieder für alle Einträge, die nicht einzeln ausgeschaltet sind.';
export const ENTRY_OFF = 'Nur dieser Eintrag hört auf, die anderen laufen weiter. Ändert sich die Adresse deines Anschlusses, stimmt sein Internet-Name nicht mehr. Das bleibt auch nach einem Neustart des Routers so, bis du wieder einschaltest.';
export const ENTRY_ON = 'Der Router meldet deine Internet-Adresse dann wieder für diesen Eintrag.';
export const ACCESS_OFF = 'Nur dieser Zugang ist dann gesperrt, die anderen gehen weiter. Führt er zu einem anderen Standort, ist der ganze Standort getrennt. Das bleibt auch nach einem Neustart des Routers so, bis du wieder einschaltest.';
export const ACCESS_ON = 'Das Gerät oder der Standort dahinter kommt dann wieder über das VPN in dein Netz.';
export const ACCESS_USED = 'Dieser Zugang ist gerade verbunden. Bist du das selbst, sperrst du dich aus, und auch ein Neustart des Routers ändert das nicht.';
export const DDNS_ON = 'Der Router meldet deine Internet-Adresse dann wieder an den Anbieter.';

// ── New devices ─────────────────────────────────────────────────────────────

const DEVICE_ERROR: Record<string, string> = {
  invalid_request: 'Bitte prüfe Name und Internet-Name. Im Namen gehen keine Anführungszeichen.',
  switched_off: 'Neue Geräte sind in den Optionen dieses Routers nicht erlaubt.',
  not_found: 'Diesen Tunnel oder dieses Gerät gibt es nicht mehr.',
  name_used: 'So heißt schon ein Gerät. Nimm einen anderen Namen, oder entferne zuerst das alte.',
  tunnel_off: 'Das VPN antwortet nicht. Ist es eingeschaltet?',
  tunnel_is_client: 'Dieses VPN führt nach draußen, zum Beispiel zu einem VPN-Anbieter. Darüber kann niemand nach Hause.',
  no_address: 'In diesem VPN ist keine Adresse frei, die Home Assistant sicher vergeben kann. Lege das Gerät in LuCI an.',
  unsaved_changes: 'Auf dem Router liegen Netzwerk-Änderungen, die noch nicht gespeichert sind. Speichere oder verwirf sie zuerst in LuCI.',
  repair_running: 'Gerade läuft eine Reparatur. Versuche es in ein paar Minuten noch einmal.',
  not_confirmed: 'Der Router hat das nicht bestätigt. Home Assistant braucht dafür SSH mit denselben Zugangsdaten.',
  not_stored: NOT_STORED_TEXT,
};

export function deviceErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  const code = err instanceof TopologyFetchError ? err.code : undefined;
  return (code && DEVICE_ERROR[code]) || 'Das hat nicht geklappt. Versuche es in einer Minute noch einmal.';
}
