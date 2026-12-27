/**
 * linksModel.ts — how good is each router's way to its next station?
 *
 * The verdict comes from the backend (diag_router_tests.py); this file only
 * puts it into plain words with one thing to do. Unknown and "not tested" are
 * never shown as good. No React, no DOM: node --test imports it.
 */

export type LinkVerdict = 'good' | 'lossy' | 'slow' | 'down' | 'silent' | 'waiting' | 'unknown';
export type LinkTone = 'ok' | 'warn' | 'bad' | 'unknown';

export interface LinkRouter {
  router_id: string;
  name: string | null;
  test: { verdict?: string; link?: string; reason?: string | null; measured_at?: number | null };
}

export interface LinksData {
  state: string;
  router_tests: boolean;
  interval_s: number;
  packets_per_test: number;
  can_change: boolean;
  routers: LinkRouter[];
}

export interface LinksApi {
  load(): Promise<LinksData>;
  /** Administrators only; the backend checks and records it. */
  switchTests(on: boolean): Promise<unknown>;
}

/** Why a router was not tested (codes of diag_router_tests.py / api.py). */
export const TEST_REASON_TEXT: Record<string, string> = {
  poll_failed: 'Router antwortet gerade nicht',
  stale: 'seit einer Weile keine Daten vom Router',
  interface_dump_missing: 'Router nennt seine Netzwerkverbindungen nicht',
  router_busy: 'Router ist gerade stark ausgelastet',
  low_memory: 'zu wenig freier Speicher auf dem Router',
  settling: 'Router wurde gerade neu gestartet',
  no_next_hop: 'Router nennt keine nächste Station (zum Beispiel bei PPPoE)',
  no_permission: 'Router erlaubt den Test nicht (Recht für „ping“ fehlt)',
  no_tool: 'Befehl „ping“ fehlt auf dem Router',
  router_unreachable: 'Router hat den Test nicht beantwortet',
  local_error: 'Router konnte den Test nicht senden',
  invalid_address: 'nächste Station hat keine prüfbare Adresse',
  timeout: 'Test hat zu lange gedauert',
  router_tests_off: 'Tests vom Router aus sind ausgeschaltet',
};

export interface LinkView {
  tone: LinkTone;
  text: string;
  /** What one can do; null when there is nothing to do. */
  advice: string | null;
}

const TO_NETWORK: Record<string, LinkView> = {
  good: { tone: 'ok', text: 'Die Verbindung zum nächsten Router ist gut.', advice: null },
  lossy: {
    tone: 'warn', text: 'Auf dem Weg zum nächsten Router gingen in den letzten 24 Stunden Daten verloren.',
    advice: 'Hängt der Router an einem Kabel, stecke es an beiden Enden neu ein und tausche es zur Probe. Ist er über WLAN verbunden, stelle ihn näher an den nächsten Router.',
  },
  slow: {
    tone: 'warn', text: 'Der Weg zum nächsten Router ist langsam.',
    advice: 'Vielleicht lädt gerade ein Gerät viel. Bleibt es dabei, stelle den Router näher an den nächsten oder verbinde ihn mit einem Kabel.',
  },
  down: {
    tone: 'bad', text: 'Der nächste Router antwortet nicht mehr.',
    advice: 'Prüfe, ob der nächste Router Strom hat und das Kabel steckt. Funktioniert das Internet hier trotzdem, beantwortet er nur die Prüfung nicht mehr. Dann musst du nichts tun.',
  },
};

const TO_PROVIDER: Record<string, LinkView> = {
  good: { tone: 'ok', text: 'Die Verbindung zum Modem oder Anbieter ist gut.', advice: null },
  lossy: {
    tone: 'warn', text: 'Zwischen diesem Router und dem Modem oder Anbieter gingen in den letzten 24 Stunden Daten verloren.',
    advice: 'Prüfe das Kabel zum Modem und starte das Modem neu. Bleibt es dabei, melde es deinem Internetanbieter.',
  },
  slow: {
    tone: 'warn', text: 'Der Weg zum Modem oder Anbieter ist langsam.',
    advice: 'Vielleicht lädt gerade ein Gerät viel. Bleibt es auch in ruhigen Zeiten dabei, melde es deinem Internetanbieter.',
  },
  down: {
    tone: 'bad', text: 'Das Modem oder der Anbieter antwortet nicht mehr.',
    advice: 'Prüfe, ob das Modem an ist und das Kabel steckt. Funktioniert das Internet trotzdem, beantwortet der Anbieter nur die Prüfung nicht mehr. Dann musst du nichts tun.',
  },
};

export function linkView(router: LinkRouter): LinkView {
  const { verdict = 'unknown', link, reason } = router.test;
  const known = (link === 'provider' ? TO_PROVIDER : TO_NETWORK)[verdict];
  if (known) return known;
  if (verdict === 'silent') {
    return { tone: 'unknown', text: 'Die nächste Station antwortet nicht auf Prüfungen. Bei vielen Anbietern ist das normal und kein Fehler.', advice: null };
  }
  if (verdict === 'waiting') return { tone: 'unknown', text: 'Wird in den nächsten Minuten zum ersten Mal geprüft.', advice: null };
  const why = reason ? TEST_REASON_TEXT[reason] : undefined;
  return { tone: 'unknown', text: `Nicht geprüft${why ? `: ${why}` : ''}.`, advice: null };
}

export const routerName = (r: LinkRouter): string => r.name?.trim() || 'Router ohne Namen';

const RANK: Record<LinkTone, number> = { bad: 0, warn: 1, unknown: 2, ok: 3 };

/** Problems first, then what is unknown, then the good ones; by name inside. */
export function sortedLinks(routers: readonly LinkRouter[]): LinkRouter[] {
  return [...routers].sort((a, b) =>
    RANK[linkView(a).tone] - RANK[linkView(b).tone] || routerName(a).localeCompare(routerName(b), 'de'));
}

export interface LinksHead { tone: LinkTone; title: string }

export function linksHead(routers: readonly LinkRouter[]): LinksHead {
  const tones = routers.map(r => linkView(r).tone);
  const n = (tone: LinkTone) => tones.filter(t => t === tone).length;
  const stuck = routers.filter(r => ['bad', 'warn'].includes(linkView(r).tone));
  if (stuck.length === 1) return { tone: linkView(stuck[0]).tone, title: `Es klemmt bei „${routerName(stuck[0])}“` };
  if (stuck.length > 1) return { tone: n('bad') > 0 ? 'bad' : 'warn', title: `Es klemmt bei ${stuck.length} Routern` };
  if (n('ok') === 0) return { tone: 'unknown', title: 'Noch kein Ergebnis' };
  if (n('unknown') > 0) return { tone: 'ok', title: `${n('ok')} von ${routers.length} Verbindungen geprüft, alle gut` };
  return { tone: 'ok', title: routers.length === 1 ? 'Die Verbindung ist gut' : 'Alle Verbindungen sind gut' };
}

/** "alle 15 Minuten", "jede Stunde", "alle 6 Stunden". */
export function everyText(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  if (minutes < 60 || minutes % 60 !== 0) return `alle ${minutes} Minuten`;
  return minutes === 60 ? 'jede Stunde' : `alle ${minutes / 60} Stunden`;
}

export function linksError(status: number | null): string {
  if (status === 401) return 'Deine Anmeldung ist abgelaufen. Lade die Seite neu.';
  if (status === 403) return 'Das darf nur ein Administrator.';
  if (status === 429) return 'Das waren zu viele Versuche. Warte ein paar Minuten.';
  return 'Das hat nicht geklappt. Versuche es gleich noch einmal.';
}
