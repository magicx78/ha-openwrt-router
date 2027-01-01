/**
 * assistApi.ts — types and client of /api/openwrt_topology/port_openings/edit
 * (port_edit.py, docs/port-openings.md): make, change and remove port forwards.
 * Administrators only. Every rule is checked by the backend, never only here.
 */

import { panelRequest, TopologyFetchError, type HassLike } from '../api';
import { NOT_STORED_TEXT, UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';

export type Protocol = 'tcp' | 'udp';

export interface PortPart {
  protocols: Protocol[];
  /** "8123" or "3478-3480". */
  outside: string;
  /** Absent = the same as outside. */
  inside?: string;
}

/** One access: it can need several ports. */
export interface Draft {
  name: string;
  ip: string;
  parts: PortPart[];
  /** Only this sender may come in; absent = everybody. */
  source?: string;
}

export interface HomeDevice {
  ip: string;
  mac?: string;
  ha_name?: string | null;
  hostname?: string | null;
  manufacturer?: string | null;
}

export interface RemovedAccess { id: string; name: string; at: number }

export interface EditRouter {
  id: string;
  name: string;
  /** The option "Portfreigaben schalten, anlegen und löschen" is on. */
  allowed: boolean;
  /** There is a WireGuard VPN on this router. */
  vpn: boolean;
  /** Internet names that lead here. */
  hosts: string[];
  removed: RemovedAccess[];
}

export interface EditInfo {
  home_assistant: { ip: string | null; port: number | null; https: boolean; cloud: boolean };
  devices: HomeDevice[];
  routers: EditRouter[];
}

export interface CheckResult {
  conflicts: Array<{ name: string; origin: string; enabled: boolean; ports: string }>;
  free_port: number | null;
  fixed_address: { state: 'fixed' | 'other' | 'self' | 'changes' | 'outside' | 'unknown'; ip: string | null };
  /** null = cannot be asked (UDP). */
  answers: boolean | null;
  upstream: 'none' | 'router' | 'cgnat' | 'unknown';
  wan_ip: string | null;
}

export interface EditApi {
  info(): Promise<EditInfo>;
  /** Looks at the router, changes nothing. `section`: the forward that is being changed. */
  check(router: string, draft: Draft, section?: string): Promise<CheckResult>;
  /** `hours`: closes by itself after that time. */
  create(router: string, draft: Draft, hours: number | null): Promise<void>;
  change(router: string, section: string, draft: Draft): Promise<void>;
  remove(router: string, sections: string[], name: string): Promise<void>;
  restore(router: string, id: string): Promise<void>;
  allow(router: string): Promise<void>;
}

export function createEditApi(getHass: () => HassLike | null): EditApi {
  const post = <T,>(action: string, router: string, body: object = {}): Promise<T> =>
    panelRequest<T>(getHass, 'POST', 'port_openings/edit', { action, router, ...body });
  return {
    info: () => panelRequest(getHass, 'GET', 'port_openings/edit'),
    check: (router, draft, section) => post('check', router, section ? { ...draft, section } : draft),
    create: (router, draft, hours) => post('create', router, hours === null ? draft : { ...draft, hours }),
    change: (router, section, draft) => post('change', router, { ...draft, section }),
    remove: (router, sections, name) => post('remove', router, { sections, name }),
    restore: (router, id) => post('restore', router, { id }),
    allow: router => post('allow', router),
  };
}

const LOOK_AGAIN = 'Sieh in der Liste nach, ob die Änderung da ist, bevor du es noch einmal versuchst.';

const TEXT: Record<string, string> = {
  invalid_name: 'Gib einen Namen mit höchstens 40 Zeichen ein, ohne Anführungszeichen, Dollarzeichen und Schrägstrich nach links.',
  invalid_ports: 'Diese Ports gehen so nicht. Erlaubt sind Zahlen von 1 bis 65535, zum Beispiel 8123, oder ein Bereich wie 5000-5010. Derselbe Port darf nur einmal vorkommen.',
  ports_do_not_match: 'Der Bereich außen und der Bereich innen müssen gleich groß sein.',
  too_many_ports: 'So viele Ports auf einmal gibt das Panel nicht frei. Gib nur die Ports frei, die der Dienst wirklich braucht.',
  invalid_address: 'Das ist keine gültige IP-Adresse. Sie sieht zum Beispiel so aus: 192.168.1.20',
  invalid_source: 'Der erlaubte Absender muss eine IPv4-Adresse oder ein Netz sein, zum Beispiel 203.0.113.7.',
  is_the_router: 'Das ist die Adresse des Routers selbst. Ihn gibt das Panel nicht frei, denn wer ihn erreicht, hat dein ganzes Netz.',
  not_at_home: 'Diese Adresse gehört zu keinem Netz deines Routers. Prüfe, ob du dich vertippt hast.',
  not_allowed: 'Das Panel darf auf diesem Router noch keine Portfreigaben ändern.',
  not_found: 'Das gibt es nicht mehr. Lade die Seite neu.',
  gone: 'Diese Freigabe steht so nicht mehr auf dem Router. Drücke auf „Neu prüfen“.',
  port_taken: 'Diesen Port benutzt schon eine andere Freigabe.',
  too_special: 'Diese Freigabe hat besondere Einstellungen, die das Panel nicht kennt. Ändere sie in der Oberfläche des Routers.',
  unsaved_changes: 'In der Oberfläche des Routers sind Änderungen an der Firewall offen, die noch niemand gespeichert hat. Speichere oder verwirf sie dort zuerst.',
  firewall_trial: 'Auf diesem Router wird gerade eine Änderung der Firewall ausprobiert. Bestätige sie oder nimm sie zurück, dann geht es hier weiter.',
  repair_running: 'Auf dem Router läuft gerade etwas anderes. Versuche es in ein paar Minuten noch einmal.',
  no_internet_zone: 'In der Firewall des Routers ist kein Bereich für das Internet zu finden.',
  unreachable: `Der Router antwortet gerade nicht. ${LOOK_AGAIN}`,
  not_confirmed: `Der Router hat die Änderung nicht bestätigt. ${LOOK_AGAIN}`,
  not_stored: NOT_STORED_TEXT,
};

export function editErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  const [code, status] = err instanceof TopologyFetchError ? [err.code, err.status] : [undefined, null];
  if (code && TEXT[code]) return TEXT[code];
  if (status === 403) return 'Das dürfen nur Administratoren.';
  return `Das hat nicht geklappt. ${LOOK_AGAIN}`;
}
