/**
 * securitySimple.ts — the Security Center in everyday words, for the view "Einfach".
 *
 * Pure logic. Rules against false alarms: only open warnings and critical
 * hints ask for something; plain information is one quiet line; a hint
 * somebody has checked is no task any more. "Nothing found" is only said
 * while data arrives, and what cannot be checked is named.
 */

import type { Device, Incident, Overview } from './securityTypes';
import { CLIENT_ROLE_LABEL } from './securityLogic.ts';
import { routerName } from '../../utils/routerNames.ts';

export type SimpleTone = 'ok' | 'warn' | 'bad' | 'unknown';

export interface SimpleHint {
  id: string;
  tone: SimpleTone;
  title: string;
  /** Device, address or router the hint is about; '' when unknown. */
  where: string;
  advice: string;
}

/** What happened and what to do, by detector (security_center.TITLES). */
export const PLAIN: Record<string, { title: string; advice: string }> = {
  wifi_auth_repeat: {
    title: 'Ein Gerät kommt nicht ins WLAN',
    advice: 'Meist ist dort noch ein altes WLAN-Passwort gespeichert. Trage es am Gerät neu ein. Kennst du das Gerät nicht, musst du nichts tun: Ohne richtiges Passwort kommt es nicht hinein.',
  },
  wifi_auth_many_clients: {
    title: 'Viele Geräte kommen nicht ins WLAN',
    advice: 'Das passiert oft, nachdem das WLAN-Passwort geändert wurde. Trage das neue Passwort an den Geräten ein.',
  },
  wifi_assoc_burst: {
    title: 'Ein Gerät verbindet sich ständig neu',
    advice: 'Schalte das WLAN am Gerät einmal aus und wieder ein. Bleibt es so, steht es vielleicht zu weit vom Router entfernt.',
  },
  wifi_deauth_cluster: {
    title: 'Geräte verlieren auffällig oft das WLAN',
    advice: 'Meist ist der Empfang schlecht oder der Kanal überlastet. Hält es an, starte den Router neu.',
  },
  wifi_multi_ap_auth: {
    title: 'Ein Gerät versucht es an mehreren Routern mit falschem Passwort',
    advice: 'Ist es dein Gerät, trage dort das WLAN-Passwort neu ein. Kennst du es nicht, musst du nichts tun: Es kommt nicht hinein.',
  },
  fw_blocked: {
    title: 'Der Router hat ungewöhnlich viele Verbindungen blockiert',
    advice: 'Die Firewall hat gearbeitet, wie sie soll. Du musst nichts tun, solange alles funktioniert.',
  },
  fw_port_scan_hint: {
    title: 'Ein Gerät tastet andere Geräte ab',
    advice: 'Der Router hat das blockiert. Netzwerk-Apps und manche Smart-TVs machen das. Prüfe, welches Gerät es ist und ob dort so eine App läuft.',
  },
  fw_mgmt_access: {
    title: 'Jemand aus dem Gäste- oder Gerätenetz wollte auf den Router',
    advice: 'Der Router hat das blockiert. Frage nach, wenn du das Gerät kennst. Sonst reicht es, das Passwort des Gäste-WLANs zu ändern.',
  },
  fw_inter_vlan: {
    title: 'Ein Gerät wollte in ein getrenntes Netz',
    advice: 'Der Router hat das blockiert. Meist sucht eine App nach Drucker oder Fernseher. Du musst nichts tun, solange nichts fehlt.',
  },
  vlan_segmentation_drift: {
    title: 'Am Router wurde die Trennung der Netze geändert',
    advice: 'Warst du oder dein Administrator das, ist alles gut. Wenn nicht, sieh in „Experte“ unter „Konfiguration“ nach, was sich geändert hat.',
  },
  dns_rate: {
    title: 'Ein Gerät fragt ungewöhnlich viele Internetadressen ab',
    advice: 'Starte das Gerät neu. Hält es an, prüfe, welche App dort läuft.',
  },
  dns_nxdomain_cluster: {
    title: 'Ein Gerät sucht viele Adressen, die es nicht gibt',
    advice: 'Oft ist eine App fehlerhaft. Installiere Updates auf dem Gerät und prüfe es auf Schadsoftware, wenn es ein Computer ist.',
  },
  dns_many_domains: {
    title: 'Ein Gerät ruft auffällig viele verschiedene Internetadressen auf',
    advice: 'Prüfe, was auf dem Gerät gerade läuft. Bei einem Gerät ohne Bildschirm hilft oft ein Update.',
  },
  dns_tunnel_hint: {
    title: 'Ein Gerät ruft sehr ungewöhnliche Internetadressen auf',
    advice: 'Installiere Updates auf dem Gerät. Ist es ein Computer, prüfe ihn auf Schadsoftware.',
  },
  trust_suspicious: {
    title: 'Ein Gerät ist mehrfach aufgefallen',
    advice: 'Kennst du das Gerät? Dann ist es meist harmlos. Wenn nicht, ändere das WLAN-Passwort: Danach kommt es nicht mehr hinein.',
  },
  admin_login_repeat: {
    title: 'Mehrmals falsches Passwort am Router',
    advice: 'Hast du dich vertippt, ist alles gut. Oft versucht es auch ein Programm mit einem alten Passwort. Warst du das nicht, prüfe, welches Gerät dahintersteckt.',
  },
  admin_login_public: {
    title: 'Jemand hat sich aus dem Internet am Router angemeldet',
    advice: 'Warst du das nicht, ändere sofort das Passwort des Routers und schließe den Zugang aus dem Internet.',
  },
  port_opening_new: {
    title: 'Ein neuer Zugang aus dem Internet ist offen',
    advice: 'Sieh in der Karte „Aus dem Internet erreichbar“ nach, wofür er ist. Brauchst du ihn nicht, schließe ihn.',
  },
  own_ssid_foreign: {
    title: 'Ein unbekannter Sender nutzt deinen WLAN-Namen',
    advice: 'Ist es ein eigener Repeater, ist alles gut. Wenn nicht, gib dein WLAN-Passwort dort nicht ein.',
  },
};
const UNKNOWN_PLAIN = {
  title: 'Etwas Ungewöhnliches ist aufgefallen',
  advice: 'Die Einzelheiten stehen in der Ansicht „Experte“ unter „Security Center“.',
};

/** From the internet the same finding weighs more. */
const FROM_INTERNET_ADVICE = 'Die Versuche kommen aus dem Internet. Dein Router ist von außen erreichbar: Schließe diesen Zugang, wenn du ihn nicht brauchst.';

function deviceName(devices: Device[], who: string | null): string | null {
  if (!who) return null;
  const d = devices.find(x => x.mac === who || x.ip === who);
  return d?.name ?? d?.hostname ?? null;
}

function whereText(i: Incident, devices: Device[]): string {
  const router = i.routerId ? routerName(i.routerId) : null;
  const name = (i.clientRole && CLIENT_ROLE_LABEL[i.clientRole]) || (i.clientName ?? deviceName(devices, i.client));
  // no pseudonyms here: they say nothing to the reader
  const device = name && i.client && name !== i.client ? `${name} (${i.client})` : name ?? i.client;
  // an address of no known device may be anywhere, also in the internet
  const label = name || /^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(i.client ?? '') ? 'Gerät' : 'Adresse';
  return [device ? `${label}: ${device}` : null, router ? `Router: ${router}` : null].filter(Boolean).join(' · ');
}

export function simpleHint(i: Incident, devices: Device[]): SimpleHint {
  const plain = Object.prototype.hasOwnProperty.call(PLAIN, i.detector ?? '') ? PLAIN[i.detector as string] : UNKNOWN_PLAIN;
  const outside = i.detector === 'admin_login_repeat' && i.evidence.includes('from_internet=True');
  return {
    id: i.id,
    tone: i.severity === 'critical' ? 'bad' : 'warn',
    title: plain.title,
    where: whereText(i, devices),
    advice: outside ? FROM_INTERNET_ADVICE : plain.advice,
  };
}

export interface SecurityHints {
  /** Open warnings and critical hints, worst and newest first. */
  todo: SimpleHint[];
  /** Open hints that are information only. */
  info: number;
  /** Checked by a person, still going on. */
  checked: number;
}

export function simpleHints(o: Overview): SecurityHints {
  const open = o.incidents.filter(i => i.status === 'open');
  const loud = open.filter(i => i.severity === 'warning' || i.severity === 'critical');
  loud.sort((a, b) =>
    Number(b.severity === 'critical') - Number(a.severity === 'critical') || (b.lastSeen ?? 0) - (a.lastSeen ?? 0));
  return {
    todo: loud.map(i => simpleHint(i, o.devices)),
    info: open.length - loud.length,
    checked: o.incidents.filter(i => i.status === 'confirmed').length,
  };
}

export type SecurityState = 'off' | 'starting' | 'blind' | 'ok' | 'todo';

export function securityState(o: Overview): SecurityState {
  if (!o.enabled) return 'off';
  if (simpleHints(o).todo.length > 0) return 'todo';
  if (!o.active || !o.ready) return 'starting';
  return (o.coverage.value ?? 0) === 0 ? 'blind' : 'ok';
}

export function securityHead(o: Overview): { tone: SimpleTone; title: string; text: string } {
  const state = securityState(o);
  const { todo } = simpleHints(o);
  switch (state) {
    case 'off':
      return {
        tone: 'unknown', title: 'Die Überwachung ist aus',
        text: 'Ob etwas Auffälliges passiert, ist deshalb nicht bekannt.',
      };
    case 'starting':
      return {
        tone: 'unknown', title: 'Die Überwachung ist noch nicht bereit',
        text: 'Warte ein paar Minuten. Bleibt es so, starte Home Assistant neu.',
      };
    case 'blind':
      return {
        tone: 'unknown', title: 'Noch keine Daten',
        text: 'Die Router haben noch nichts geliefert. Nach ein paar Minuten steht hier mehr.',
      };
    case 'ok':
      return { tone: 'ok', title: 'Nichts Auffälliges', text: 'Du musst nichts tun.' };
    case 'todo':
      return {
        tone: todo.some(h => h.tone === 'bad') ? 'bad' : 'warn',
        title: todo.length === 1 ? 'Eine Sache solltest du ansehen' : `${todo.length} Dinge solltest du ansehen`,
        text: 'Das sind Hinweise, keine Beweise. Oft gibt es eine harmlose Erklärung.',
      };
  }
}

/** Checks in everyday words, by the data source they need. */
const CHECKS: ReadonlyArray<readonly [string, string]> = [
  ['security.center.wifi_events', 'Anmeldungen am WLAN'],
  ['security.center.admin_login_log', 'Anmeldungen am Router'],
  ['security.center.client_history', 'neue und auffällige Geräte'],
  ['config.drift', 'Änderungen am Router'],
  ['security.center.firewall_log', 'blockierte Verbindungen'],
  ['security.center.dns_query_log', 'aufgerufene Internetadressen'],
];

function listText(items: string[]): string {
  return items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} und ${items[items.length - 1]}`;
}

/** What is and what is not being checked right now, as two sentences. */
export function checkedText(o: Overview): string[] {
  const has = (list: string[]) => CHECKS.filter(([source]) => list.includes(source)).map(([, text]) => text);
  const yes = has(o.coverage.available);
  const no = has([...o.coverage.missing, ...o.coverage.stale]);
  return [
    ...(yes.length > 0 ? [`Geprüft werden ${listText(yes)}.`] : []),
    ...(no.length > 0 ? [`Zurzeit nicht geprüft werden ${listText(no)}, weil dafür Daten fehlen.`] : []),
  ];
}

/** Quiet lines below the list: information and checked hints. */
export function quietText(o: Overview): string[] {
  const { info, checked } = simpleHints(o);
  return [
    ...(info > 0 ? [`${info === 1 ? 'Eine Beobachtung' : `${info} Beobachtungen`} ohne Handlungsbedarf ${info === 1 ? 'steht' : 'stehen'} in „Experte“ unter „Security Center“.`] : []),
    ...(checked > 0 ? [`${checked === 1 ? 'Ein Hinweis wurde' : `${checked} Hinweise wurden`} schon als in Ordnung markiert.`] : []),
  ];
}
