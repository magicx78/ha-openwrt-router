/**
 * changeApi.ts — types and client of /api/openwrt_router/changes
 * (docs/changes.md), administrators only.
 */

import { apiRequest, TopologyFetchError, type HassLike } from '../api';
import { NOT_STORED_TEXT, UNCONFIRMED_TEXT, isUnconfirmed } from '../brand/plainError';

export type ChangeStatus = 'undoable' | 'back' | 'superseded' | 'changed' | 'offline' | 'unknown' | 'final';

export interface ChangeRow {
  id: string;
  /** Seconds since 1970. */
  ts: number;
  action: string;
  kind: string;
  name: string;
  before: unknown;
  after: unknown;
  detail: Record<string, unknown>;
  bands: string[];
  routers: string[];
  /** Technical names on the routers, for "Experte". */
  refs: string[];
  origin: string;
  user: string | null;
  /** false: the router did not confirm the write. */
  ok: boolean;
  status: ChangeStatus;
  /** Ask once more before taking it back. */
  confirm: boolean;
  /** This row took another one back. */
  undo_of: string | null;
  undone_at: number | null;
  /** The row that brings the change in again. */
  redo: string | null;
  redo_confirm: boolean;
}

export interface ChangeApi {
  load(): Promise<ChangeRow[]>;
  undo(id: string, confirmed: boolean): Promise<ChangeRow[]>;
}

const undone = new Set<() => void>();

/** Call `listener` after something was taken back, for lists that are open next to this one. */
export function onUndone(listener: () => void): () => void {
  undone.add(listener);
  return () => { undone.delete(listener); };
}

export function createChangeApi(getHass: () => HassLike | null): ChangeApi {
  const rows = (body: { changes: ChangeRow[] }) => body.changes;
  return {
    load: () => apiRequest<{ changes: ChangeRow[] }>(getHass, 'GET', 'openwrt_router/changes').then(rows),
    undo: (id, confirmed) => apiRequest<{ changes: ChangeRow[] }>(getHass, 'POST', 'openwrt_router/changes/undo', { id, confirmed }).then(rows).finally(() => undone.forEach(tell => tell())),
  };
}

export function changeErrorCode(err: unknown): string | undefined {
  return err instanceof TopologyFetchError ? err.code : undefined;
}

export function changeErrorText(err: unknown): string {
  // no answer came back (502, 504, connection lost): it may have arrived, so no advice to send it again
  if (isUnconfirmed(err)) return UNCONFIRMED_TEXT;
  switch (changeErrorCode(err)) {
    case 'busy': return 'Gerade läuft schon eine andere Änderung. Versuche es in ein paar Minuten noch einmal.';
    case 'repair_running': return 'Die Selbstheilung arbeitet gerade an diesem Router. Versuche es in ein paar Minuten noch einmal.';
    case 'tunnel_in_use': return 'Über dieses VPN ist gerade jemand verbunden. Tippe innerhalb einer Minute noch einmal, wenn es trotzdem aus soll.';
    case 'vpn_access_in_use': return 'Dieser Zugang ist gerade verbunden. Tippe innerhalb einer Minute noch einmal, wenn er trotzdem aus soll.';
    case 'vpn_access_same_address': return 'Ein anderer VPN-Zugang hat dieselbe Adresse und ist an. Schalte den zuerst aus.';
    case 'ddns_all_entries_off': return 'Alle Einträge sind einzeln ausgeschaltet. Schalte den Eintrag ein, den du brauchst.';
    case 'link_off_blocked': return 'Über dieses WLAN sind Router miteinander verbunden. Es bleibt an, damit keiner den Anschluss verliert.';
    case 'pause_not_allowed':
    case 'remote_not_allowed':
    case 'authorization_denied': return 'Das dürfen nur Administratoren.';
    case 'not_stored': return NOT_STORED_TEXT;
    case 'unsaved_changes': return 'Auf dem Router warten noch ungespeicherte Änderungen. Speichere oder verwirf sie zuerst dort.';
    case 'firewall_trial': return 'Gerade wird eine Änderung an der Firewall ausprobiert. Warte, bis sie fertig ist.';
    case 'port_taken': return 'Der Port ist inzwischen für etwas anderes vergeben. Es wurde nichts geändert.';
    case 'gone': return 'Diese Portfreigabe gibt es so nicht mehr. Es wurde nichts geändert.';
    case 'not_allowed': return 'Das Ändern von Portfreigaben ist für diesen Router ausgeschaltet.';
    case 'firewall_off': return 'Änderungen an der Firewall sind ausgeschaltet. Beim ersten Schalter unter „Firewall“ fragt Home Assistant, ob es ändern darf.';
    case 'firewall_no_file': return 'Der alte Stand der Firewall ist nicht mehr gespeichert. Es wurde nichts geändert.';
    case 'firewall_refused': return 'Mit den alten Firewall-Regeln wäre etwas nicht mehr erreichbar oder zu weit offen. Es wurde nichts geändert.';
    case 'firewall_went_back': return 'Das hat nicht geklappt. Die Router benutzen weiter die jetzigen Firewall-Regeln.';
    case 'firewall_unclear': return 'Nicht jeder Router hat es bestätigt. Sieh unter „Firewall“ nach, was gerade gilt.';
    case 'is_superseded': return 'Das wurde danach noch einmal geändert. Nimm zuerst die neuere Änderung zurück.';
    case 'is_changed': return 'Auf dem Router ist es inzwischen anders eingestellt. Es wurde nichts geändert.';
    case 'is_back': return 'Es ist schon wieder wie vorher.';
    case 'is_offline':
    case 'is_unknown':
    case 'unreachable':
    case 'no_answer': return 'Der Router antwortet gerade nicht. Sieh in ein paar Minuten nach, ob es geklappt hat.';
    default: return 'Das hat nicht geklappt. Bitte versuche es noch einmal.';
  }
}
