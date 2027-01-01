// One spot behind several routers that do not answer (docs/status-claims.md,
// "Gemeinsame Störung"). Pure logic over the snapshot, no module needed: a
// router, the main router or a switch that is down itself, and the routers
// that hang on it and do not answer either. Only an uplink with evidence
// counts (`uplinkGuess`), and it is the last known one. That the spot is the
// cause is likely, never proven, and the texts say so.
import type { AccessPoint, TopologyData } from './types';

export interface SharedCause {
  /** Node id of the spot. */
  id: string;
  name: string;
  kind: 'gateway' | 'router' | 'switch';
  /** Routers behind the spot that do not answer, nearest first as listed. */
  behind: Array<{ id: string; name: string }>;
}

export function sharedCauses(data: TopologyData): SharedCause[] {
  if (data.noRouters) return [];
  const gw = data.gateway;
  const aps = new Map(data.accessPoints.map(a => [a.id, a]));
  const switches = new Map((data.switchNodes ?? []).map(s => [s.id, s]));
  const onSwitch = new Map<string, AccessPoint[]>();
  for (const ap of data.accessPoints) {
    if (switches.has(ap.uplinkTo)) onSwitch.set(ap.uplinkTo, [...(onSwitch.get(ap.uplinkTo) ?? []), ap]);
  }
  // A switch read over SNMP is down when it does not answer. One that is only
  // inferred cannot be asked: it counts when at least two routers hang on it
  // and none of them answers.
  const switchDown = (id: string): boolean => {
    const s = switches.get(id);
    const kids = onSwitch.get(id) ?? [];
    if (!s || kids.length === 0) return false;
    return s.managed ? s.reachable === false : kids.length >= 2 && kids.every(k => k.status === 'offline');
  };

  const causes = new Map<string, SharedCause>();
  for (const ap of data.accessPoints) {
    if (ap.status !== 'offline') continue;
    let root: SharedCause = { id: ap.id, name: ap.name, kind: 'router', behind: [] };
    const seen = new Set([ap.id]);
    for (let cur = ap; !cur.uplinkGuess && !seen.has(cur.uplinkTo);) {
      const up = cur.uplinkTo;
      seen.add(up);
      if (up === gw.id) {
        if (gw.status === 'offline') root = { id: gw.id, name: gw.name, kind: 'gateway', behind: [] };
        break;
      }
      const sw = switches.get(up);
      if (sw) {
        if (switchDown(up)) root = { id: sw.id, name: sw.label, kind: 'switch', behind: [] };
        break;
      }
      const parent = aps.get(up);
      if (!parent || parent.status !== 'offline') break;
      root = { id: parent.id, name: parent.name, kind: 'router', behind: [] };
      cur = parent;
    }
    if (root.id === ap.id) continue;
    const cause = causes.get(root.id) ?? root;
    cause.behind.push({ id: ap.id, name: ap.name });
    causes.set(root.id, cause);
  }
  return [...causes.values()];
}

/** The one sentence for a spot; `n` routers behind it do not answer. */
export function sharedTitle(cause: SharedCause): string {
  const n = cause.behind.length;
  if (cause.kind === 'switch') {
    return n === 1
      ? `Hinter dem Verteiler „${cause.name}“ antwortet ein Router nicht`
      : `Hinter dem Verteiler „${cause.name}“ antworten ${n} Router nicht`;
  }
  const who = cause.kind === 'gateway' ? 'Der Hauptrouter' : `Router „${cause.name}“`;
  return n === 1
    ? `${who} antwortet nicht, ein weiterer hängt an ihm`
    : `${who} antwortet nicht, ${n} weitere hängen an ihm`;
}

export const SHARED_ADVICE = 'Wahrscheinlich dieselbe Ursache. Prüfe zuerst Strom und Kabel an dieser Stelle. Die anderen Router melden sich meist von selbst zurück.';
