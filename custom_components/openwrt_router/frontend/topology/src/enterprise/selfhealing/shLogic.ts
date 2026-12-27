/**
 * shLogic.ts — pure logic of the "Self-Healing" tab: parsers of the five
 * GET routes of heal_views.py, the error mapping, the texts of codes, the
 * rule when a control may be shown (controlsAllowed) and the small view
 * helpers. No React, no network.
 *
 * Rule "truth or unknown": a value the server did not send, or sent in an
 * unexpected form, is null and shown as "unbekannt" (with the reason where
 * there is one), never as 0, "aus" or OK. A code without a German text is
 * shown as the raw code. An answer of the wrong shape (no JSON, a list that
 * is not a list, a record without its id) is an error (ShApiError
 * 'invalid_body'), never an empty or calm state.
 */

import { DASH, POLL_MIN_MS, routerLabel, shouldFetch } from '../wifi/wifiLogic.ts';
import {
  ACTION_TEXT, ACTOR_TEXT, APPROVAL_TEXT, CAUSE_LEVEL_TEXT, CAUSE_STATUS_TEXT, CAUSE_TEXT, CHECK_ID_TEXT, CHECK_STATUS_TEXT,
  CHECK_TEXT, COMPONENT_TEXT, DISRUPTION_TEXT, ESCALATION_TEXT, FACT_TEXT, FAMILY_TEXT, IMPACT_TEXT, INCIDENT_TEXT,
  MODE_TEXT, OUTCOME_TEXT, PERMISSION_TEXT, PLAYBOOK_TEXT, REASON_PATTERNS, REASON_TEXT, ROLLBACK_MECHANISM_TEXT,
  ROLLBACK_STATUS_TEXT, ROUTE_TEXT, STATE_TEXT, VERIFICATION_TEXT,
} from './shTexts.ts';
import type {
  ActionList, ActionRow, BreakerKey, Candidate, Cause, Change, Check, Contribution, Counts, Decision, Detail, Escalation,
  EscalationItem, Explanation, Facts, Factor, Flags, Gate, HistoryEntry, Hold, Impact, Neighbour, NeighbourReason, Opt, Overview, Plan, PlanCheck,
  PlanPreflight, Policy, RecordDetail, Risk, RouterRow, RouterSetting, Rule, Settings,
} from './shTypes';

export { DASH, POLL_MIN_MS };

// ── Constants ────────────────────────────────────────────────────────────

export const TAB_ID = 'selfhealing';
export const TAB_TITLE = 'Self-Healing';
/** After Network Diagnostics (30), before WiFi Intelligence (40). */
export const TAB_ORDER = 35;

export const UNKNOWN = 'unbekannt';

/**
 * The line at the top of the tab, in every state (also loading, error and
 * off). The delivery latch decides which one: shut (the shipped default, or
 * unknown) says "observes only"; open says "only with an approval". No
 * version or date is promised.
 */
export const OBSERVE_TITLE = 'Reparaturen sind in dieser Version noch nicht freigeschaltet; Self-Healing beobachtet nur.';
export const OBSERVE_TEXT =
  'Self-Healing zeichnet Vorfälle auf, analysiert sie und zeigt, was es vorschlagen würde und warum. '
  + 'Es führt nichts aus, ruft keinen Router auf und ändert keine Konfiguration. Ob und wann Reparaturen freigeschaltet werden, '
  + 'entscheidet ein späteres Update; bis dahin hat dieser Tab keine Knöpfe, die etwas ändern.';
export const RELEASED_TITLE = 'Reparaturen nur mit ausdrücklicher Freigabe eines Administrators.';
export const RELEASED_TEXT =
  'Self-Healing schlägt Reparaturen vor. Eine Reparatur läuft erst, wenn ein Administrator nach der Vorabprüfung ausdrücklich freigibt; '
  + 'ohne Rückfrage nur, was im Abschnitt „Automatik“ dafür eingeschaltet ist. Einen automatischen Rollback gibt es nicht.';
/** Administrators with an open latch but without a login session (a long-lived token): they read, they do not change. */
export const NO_SESSION_TEXT =
  'Ändern geht nur mit einer Anmelde-Sitzung im Browser, nicht mit einem langlebigen Zugriffstoken. Hier wird nur angezeigt.';
export const ROLLBACK_LINE = 'Automatischer Rollback: auf dieser Plattform nicht verfügbar.';
export const OFF_TITLE = 'Self-Healing ist ausgeschaltet.';
export const OFF_HOW =
  'Einstellungen → Geräte & Dienste → OpenWrt Router → einen Router → Konfigurieren → „Selbstheilung: Störungen beobachten“ einschalten. Der Schalter gilt für alle Router; gespeicherte Datensätze bleiben erhalten.';
export const NOT_RUNNING_TEXT = 'Self-Healing läuft gerade nicht (ausgeschaltet oder noch nicht gestartet).';
export const LOADING_TEXT = 'Self-Healing wird geladen …';
export const EMPTY_TITLE = 'Noch nichts beobachtet.';
export const EMPTY_TEXT =
  'Sobald Network Intelligence auf einem Router einen Wurzelvorfall meldet, legt Self-Healing hier einen Datensatz an und zeigt, was es vorschlagen würde. Bis dahin gibt es nichts zu zeigen – das ist kein Fehler.';
export const MASKED_TEXT =
  'Router, Vorfälle, Datensätze und Erklärungen sehen nur Administratoren. Hier stehen nur die Zahlen.';
export const NO_CANDIDATE_TEXT =
  'Der Server nennt keinen Kandidaten: Der Datensatz bewertet nur (nur lesend); für ihn schlägt keine Quelle eine Reparaturaktion vor.';
export const CANDIDATE_LABEL = 'Kandidat – nicht ausgeführt';
export const CANDIDATE_NOTE =
  'Nur zur Erklärung: So würde die Richtlinie über diese Aktion entscheiden. Sie ist nicht die Entscheidung des Datensatzes und läuft nie von selbst.';
/** The line under a hold whose reason speaks of an action's outcome (the tab never ran one). */
export const HOLD_OUTCOME_NOTE =
  'Die Sperre steht so im gespeicherten Zustand von Self-Healing und bleibt, bis ein Administrator sie aufhebt.';
/** Hold reasons that speak of an action's outcome (heal_model.HoldReason). */
export const OUTCOME_HOLDS: readonly string[] = ['outcome_unknown', 'outcome_escalated'];
/** Next to every mode other than "observe", while the latch is shut. */
export const MODE_NOTE = 'Solange Reparaturen nicht freigeschaltet sind, wird trotzdem nichts ausgeführt.';
export const ROUTERS_MISSING_TEXT =
  'Die Router-Liste fehlt in der Antwort des Servers – welche Router Self-Healing kennt und in welchem Modus, ist unbekannt.';
export const STALE_LABEL = 'Veraltet';
/** The overview states this tab knows; any other is shown raw. */
export const KNOWN_STATUS: readonly string[] = ['on', 'module_disabled'];
/** Every request of the tab ends after this (no other tab has a timeout; DECIDED: 30 s). */
export const REQUEST_TIMEOUT_MS = 30_000;
/**
 * Under a policy whose missing facts include `open_security_findings` (package
 * K1): the Security Center gave no answer, so the risk is high and the
 * candidate cannot be assessed. It names the possible causes, never claims
 * one, and points at the Security Center, not at a new diagnosis.
 */
export const SECURITY_FACT = 'open_security_findings';
export const SECURITY_UNKNOWN_TEXT =
  'Vom Security Center liegt keine Antwort vor (ausgeschaltet, noch nicht bereit oder seine Erkennungen sind nicht lesbar). '
  + 'Ohne die Zahl offener Sicherheitserkennungen gilt das Risiko als hoch, deshalb lässt sich dieser Kandidat nicht bewerten. '
  + 'Eine neue Netzwerkdiagnose ändert daran nichts; erst eine Antwort des Security Centers.';
export const BLOCKED_RISKY_UNKNOWN = 'Keine der lesenden Routen liefert diese Zahl.';

export const RISK_TEXT: Readonly<Record<number, string>> = {
  0: 'Risiko 0 – nur lesend',
  1: 'Risiko 1 – niedrig',
  2: 'Risiko 2 – mittel',
  3: 'Risiko 3 – hoch',
};

/** Open states of a record (everything that is not terminal). */
export const OPEN_STATES: readonly string[] = [
  'detected', 'analyzed', 'proposed', 'preflight', 'waiting_approval', 'approved', 'executing', 'verifying', 'failed',
  'rollback_pending', 'rolling_back',
];
export const ALL_STATES: readonly string[] = [
  ...OPEN_STATES, 'resolved', 'rejected', 'cancelled', 'rolled_back', 'escalated', 'manual_recovery_required',
];

export const ROUTER_ID_RE = /^rtr_[0-9a-f]{32}$/;
export const ACTION_ID_RE = /^rem_[0-9a-f]{32}$/;
/** Codes the server sends (states, reasons, incident types …): never free text. */
const CODE_RE = /^[A-Za-z0-9_.:-]{1,64}$/;

// ── Errors ───────────────────────────────────────────────────────────────

export class ShApiError extends Error {
  readonly status: number | null;
  readonly code: string;
  readonly details: { field?: string; reason?: string };

  constructor(status: number | null, code: string, details: { field?: string; reason?: string } = {}) {
    super(`self-healing api ${status ?? '-'} ${code || 'unknown'}`);
    this.name = 'ShApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export type ErrorKind = 'failed' | 'forbidden' | 'gone' | 'off' | 'missing' | 'invalid' | 'broken' | 'timeout';
export interface ErrorInfo {
  kind: ErrorKind;
  message: string;
  /** A few words for the "outdated" note above an answer from before. */
  short: string;
  retry: boolean;
}

/** The answer had status 2xx but no JSON or the wrong shape (`field`: what was wrong). */
export function invalidBody(field: string, status: number | null = null): ShApiError {
  return new ShApiError(status, 'invalid_body', { field });
}

/** What a failed request means. `of`: the overview (the tab's first answer), the list or one record. */
export function errorInfo(err: unknown, of: 'overview' | 'list' | 'record' = 'overview'): ErrorInfo {
  const failed = of === 'record'
    ? 'Der Datensatz konnte nicht geladen werden. Was angezeigt war, ist eventuell nicht mehr aktuell.'
    : 'Self-Healing konnte nicht geladen werden. Es wird nichts als „in Ordnung“ angezeigt, solange keine Antwort da ist.';
  const what = of === 'record' ? 'zum Datensatz' : of === 'list' ? 'der Liste' : 'von Self-Healing';
  if (!(err instanceof ShApiError)) return { kind: 'failed', message: failed, short: 'keine Antwort vom Server', retry: true };
  if (err.code === 'invalid_body') {
    const field = err.details.field && CODE_RE.test(err.details.field) ? err.details.field : null;
    return {
      kind: 'broken',
      message: `Die Antwort ${what} war nicht lesbar (Status ${err.status ?? UNKNOWN}${field ? `, Teil ${field}` : ''}). Es wird nichts daraus angezeigt – auch nicht als leer oder „in Ordnung“.`,
      short: 'Antwort nicht lesbar',
      retry: true,
    };
  }
  if (err.code === 'timeout') {
    return {
      kind: 'timeout',
      message: `Keine Antwort ${what} innerhalb von ${REQUEST_TIMEOUT_MS / 1000} s. Es wird nichts als „in Ordnung“ angezeigt, solange keine Antwort da ist.`,
      short: `keine Antwort in ${REQUEST_TIMEOUT_MS / 1000} s`,
      retry: true,
    };
  }
  switch (err.status) {
    case 401:
      return { kind: 'forbidden', message: 'Die Anmeldung ist abgelaufen. Bitte die Seite neu laden.', short: 'Anmeldung abgelaufen', retry: false };
    case 403:
      return {
        kind: 'forbidden',
        message: of === 'overview'
          ? 'Nur für Administratoren. Ein Administrator kann das Panel in den Optionen („Panel für alle Benutzer öffnen“) freigeben; dann sind die Zahlen für alle sichtbar.'
          : 'Nur für Administratoren.',
        short: 'nur für Administratoren',
        retry: false,
      };
    case 404:
      if (err.code === 'unknown_action') {
        return { kind: 'missing', message: 'Diesen Datensatz gibt es nicht mehr (aufgeräumt oder der Speicher wurde neu angelegt).', short: 'Datensatz nicht mehr vorhanden', retry: false };
      }
      // no route: the module was off when Home Assistant started (routes are registered with the first start)
      return { kind: 'off', message: NOT_RUNNING_TEXT, short: 'Self-Healing läuft nicht', retry: true };
    case 410:
      return { kind: 'gone', message: 'Die Integration wurde entladen.', short: 'Integration entladen', retry: false };
    case 503:
      if (err.code === 'not_running') return { kind: 'off', message: NOT_RUNNING_TEXT, short: 'Self-Healing läuft nicht', retry: true };
      return { kind: 'failed', message: failed, short: 'Server nicht bereit', retry: true };
    case 400: {
      const field = err.details.field && CODE_RE.test(err.details.field) ? err.details.field : null;
      return { kind: 'invalid', message: `Ungültige Anfrage${field ? ` (Feld ${field})` : ''}.`, short: 'ungültige Anfrage', retry: false };
    }
    default:
      return { kind: 'failed', message: failed, short: err.status !== null ? `Fehler ${err.status}` : 'keine Antwort vom Server', retry: true };
  }
}

/**
 * The note above an answer kept from before a failed refresh: it says the
 * values are old and from when, never that nothing is shown.
 */
export function staleText(ts: number | null | undefined, err: unknown): string {
  const why = errorInfo(err).short;
  const when = timeText(ts);
  return when === UNKNOWN
    ? `Aktualisieren fehlgeschlagen (${why}). Die Werte unten stammen aus einer früheren Antwort (Stand unbekannt) und können veraltet sein.`
    : `Aktualisieren fehlgeschlagen (${why}). Die Werte unten sind vom ${when} und können veraltet sein.`;
}

// ── Reading values (unknown stays null) ─────────────────────────────────

type Obj = Record<string, unknown>;

function obj(v: unknown): Obj | null {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : null;
}
function arr(v: unknown): unknown[] {
  return Array.isArray(v) ? v : [];
}
function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}
function int(v: unknown): number | null {
  const n = num(v);
  return n !== null && Number.isInteger(n) ? n : null;
}
/** A count: a whole number >= 0; anything else (also a negative number) is unknown. */
function count(v: unknown): number | null {
  const n = int(v);
  return n !== null && n >= 0 ? n : null;
}
function bool(v: unknown): boolean | null {
  return typeof v === 'boolean' ? v : null;
}
/** A code of the server (short, no spaces); anything else is unknown. */
function code(v: unknown): string | null {
  return typeof v === 'string' && CODE_RE.test(v) ? v : null;
}
function codes(v: unknown): string[] {
  return arr(v).map(code).filter((c): c is string => c !== null);
}
/** A hash the server binds an approval to (64 hex). */
export const HASH_RE = /^[0-9a-f]{64}$/;
/** One part of a breaker key as heal_views accepts it (action type, component): the model's token rule (heal_model._TOKEN_RE). */
/** A neighbour token (heal_preflight.NEIGHBOUR_TOKEN_RE) and the most the routes take (NEIGHBOURS_MAX). */
export const NEIGHBOUR_TOKEN_RE = /^n[0-9a-f]{16}$/;
export const NEIGHBOURS_MAX = 16;
export const BREAKER_PART_RE = /^[A-Za-z0-9][A-Za-z0-9_.:@-]{0,63}$/;
function breakerPart(v: unknown): string | null {
  return typeof v === 'string' && BREAKER_PART_RE.test(v) ? v : null;
}
function hash(v: unknown): string | null {
  return typeof v === 'string' && HASH_RE.test(v) ? v : null;
}
/** Looks like an address (IPv4, MAC, IPv6): never shown as a name, whatever the server sends. */
const ADDRESS_LIKE = /\b\d{1,3}(?:\.\d{1,3}){3}\b|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}|[0-9a-f]{0,4}:[0-9a-f]{0,4}:[0-9a-f:]*/i;
/** A router name: 1..64 printable characters, no address; anything else is no name (null). */
export function nameOf(v: unknown, routerId: string | null = null): string | null {
  if (typeof v !== 'string') return null;
  const t = v.replace(/\s+/g, ' ').trim();
  // eslint-disable-next-line no-control-regex
  if (!t || t.length > 64 || /[\u0000-\u001f\u007f]/.test(t) || ADDRESS_LIKE.test(t)) return null;
  if (idDerived(t, routerId)) return null;
  return t;
}

/**
 * A "name" that only carries an id is none (the server drops these too,
 * heal_views._plain_name): an internal id (rtr_…, rem_…, a 26-char entry
 * ULID), the router's own id, or a piece of it of six or more characters.
 */
export function idDerived(name: string, routerId: string | null = null): boolean {
  const f = name.toLowerCase();
  if (/\b(rtr|rem)_[0-9a-f]{6,}/.test(f) || /\b[0-9a-hjkmnp-tv-z]{26}\b/.test(f)) return true;
  if (routerId) {
    const id = routerId.toLowerCase();
    if (f.includes(id) || (f.length >= 6 && id.includes(f.replace(/^router\s+/, '')))) return true;
  }
  return false;
}
function routerId(v: unknown): string | null {
  return typeof v === 'string' && ROUTER_ID_RE.test(v) ? v : null;
}
function actionId(v: unknown): string | null {
  return typeof v === 'string' && ACTION_ID_RE.test(v) ? v : null;
}
/** A key that may be missing (undefined), explicitly null (null), or a value; a malformed value is unknown. */
function opt<T>(o: Obj | null, key: string, read: (v: unknown) => T | null): Opt<T> {
  if (!o || !Object.prototype.hasOwnProperty.call(o, key)) return undefined;
  const v = o[key];
  if (v === null) return null;
  const r = read(v);
  return r === null ? undefined : r;
}
/** A list that may be missing (undefined: unknown); an explicit null is "none" ([]). */
function optList<T>(o: Obj | null, key: string, read: (x: unknown) => T): T[] | undefined {
  if (!o || !Object.prototype.hasOwnProperty.call(o, key)) return undefined;
  const v = o[key];
  if (v === null) return [];
  return Array.isArray(v) ? v.map(read) : undefined;
}

export function parseHold(v: unknown): Hold | null {
  const h = obj(v);
  if (!h) return null;
  return {
    reason: code(h.reason),
    fleet: bool(h.fleet),
    noEnd: bool(h.no_end),
    remainingS: num(h.remaining_s),
    actionId: actionId(h.action_id),
  };
}

function parseRouter(v: unknown): RouterRow | null {
  const r = obj(v);
  const id = r ? routerId(r.router_id) : null;
  if (!r || !id) return null;
  return {
    routerId: id,
    name: nameOf(r.name, id),
    loaded: bool(r.loaded),
    configuredMode: code(r.configured_mode),
    effectiveMode: code(r.effective_mode),
    held: bool(r.held),
    hold: parseHold(r.hold),
    open: count(r.open),
    released: bool(r.released),
  };
}

function parseCounts(v: unknown): Counts {
  const c = obj(v) ?? {};
  const by = obj(c.by_state) ?? {};
  const byState: Record<string, number> = {};
  let byStateUnreadable = 0;
  for (const [k, n] of Object.entries(by)) {
    const value = count(n);
    if (code(k) && value !== null) byState[k] = value;
    else byStateUnreadable += 1;
  }
  return {
    total: count(c.total), open: count(c.open), byState, byStateUnreadable,
    routers: count(c.routers), routersHeld: count(c.routers_held),
  };
}

function parseEscalation(v: unknown): Escalation | null {
  const e = obj(v);
  if (!e) return null;
  const c = obj(e.counts) ?? {};
  const f = obj(e.fleet) ?? {};
  return {
    breakersOpen: count(c.breakers_open),
    breakersHalfOpen: count(c.breakers_half_open),
    fleet: {
      paused: bool(f.paused), cause: code(f.cause), remainingS: num(f.remaining_s), endUnknown: bool(f.end_unknown),
      failures24h: count(f.failures_24h), threshold: count(f.threshold),
    },
    keys: arr(e.keys).map((x): BreakerKey => {
      const k = obj(x) ?? {};
      return {
        routerId: routerId(k.router_id), actionType: code(k.action_type), phase: code(k.phase), failures: count(k.failures),
        cause: code(k.cause), cooldownRemainingS: num(k.cooldown_remaining_s),
      };
    }),
    items: arr(e.items).map((x): EscalationItem => {
      const i = obj(x) ?? {};
      return {
        kind: code(i.kind), cause: code(i.cause), routerId: routerId(i.router_id), actionId: actionId(i.action_id),
        actionType: code(i.action_type), component: breakerPart(i.component), sinceSAgo: num(i.since_s_ago), remainingS: num(i.remaining_s),
      };
    }),
    itemsDropped: count(e.items_dropped),
  };
}

export function parseOverview(body: unknown): Overview {
  const b = obj(body);
  if (!b) throw invalidBody('body');
  if (typeof b.status !== 'string') throw invalidBody('status');
  if (!obj(b.counts)) throw invalidBody('counts');
  const f = obj(b.fleet) ?? {};
  const routers = Array.isArray(b.routers)
    ? b.routers.map(parseRouter).filter((r): r is RouterRow => r !== null)
    : null;
  const routersUnreadable = Array.isArray(b.routers) && routers !== null ? b.routers.length - routers.length : 0;
  return {
    // the raw status, also one this tab does not know (an odd one is cut to 64 characters, never dropped)
    status: code(b.status) ?? b.status.slice(0, 64),
    generatedAt: num(b.generated_at),
    releaseMode: code(b.release_mode),
    writePath: bool(b.write_path),
    writePathReleased: bool(b.write_path_released),
    viewer: obj(b.viewer) ? { admin: bool(obj(b.viewer)!.admin), session: bool(obj(b.viewer)!.session) } : null,
    escalation: parseEscalation(b.escalation),
    automaticRollback: code(b.automatic_rollback),
    fleet: {
      paused: bool(f.paused),
      held: bool(f.held),
      pauseReason: code(f.pause_reason),
      pauseRemainingS: num(f.pause_remaining_s),
      hold: parseHold(f.hold),
    },
    counts: parseCounts(b.counts),
    lastActivity: num(b.last_activity),
    routers,
    routersUnreadable,
    pendingIncidents: count(b.pending_incidents),
  };
}

function parseFlags(v: unknown): Flags {
  const f = obj(v) ?? {};
  return {
    interrupted: bool(f.interrupted),
    inMaintenance: bool(f.in_maintenance),
    acknowledgedByAdmin: bool(f.acknowledged_by_admin),
    holdReleased: bool(f.hold_released),
  };
}

function parseRow(v: unknown): ActionRow | null {
  const a = obj(v);
  const id = a ? actionId(a.action_id) : null;
  if (!a || !id) return null;
  const decision = obj(a.decision);
  return {
    actionId: id,
    routerId: routerId(a.router_id),
    state: code(a.state),
    terminal: bool(a.terminal),
    createdAt: num(a.created_at),
    updatedAt: num(a.updated_at),
    actionType: code(a.action_type),
    incidentId: code(a.incident_id),
    incidentType: code(a.incident_type),
    incidentReopen: count(a.incident_reopen),
    // the list sends cause_code/cause_level and the outcome; the detail sends objects
    causeCode: causeCodeOf(a),
    causeLevel: code(a.cause_level) ?? code(obj(a.cause)?.level),
    decision: code(a.decision) ?? (decision ? code(decision.outcome) : null),
    riskClass: int(a.risk_class) ?? int(obj(a.risk)?.risk_class),
    flags: parseFlags(a.flags),
  };
}

/** The cause code of a list row (`cause_code`) or a detail (`cause.code`): missing is unknown, null is "no cause". */
function causeCodeOf(a: Obj): Opt<string> {
  if (Object.prototype.hasOwnProperty.call(a, 'cause_code')) return opt(a, 'cause_code', code);
  if (!Object.prototype.hasOwnProperty.call(a, 'cause')) return undefined;
  if (a.cause === null) return null;
  const c = obj(a.cause);
  return c ? opt(c, 'code', code) : undefined;
}

export function parseActions(body: unknown): ActionList {
  const b = obj(body);
  if (!b) throw invalidBody('body');
  if (!Array.isArray(b.actions)) throw invalidBody('actions');
  const actions = b.actions.map(parseRow).filter((r): r is ActionRow => r !== null);
  return {
    generatedAt: num(b.generated_at),
    total: count(b.total),
    limit: count(b.limit),
    offset: count(b.offset),
    actions,
    received: b.actions.length,
    unreadable: b.actions.length - actions.length,
  };
}

function parseDecision(v: unknown): Decision | null {
  const d = obj(v);
  if (!d) return null;
  return {
    outcome: code(d.outcome),
    score: num(d.score),
    factors: arr(d.factors).map((x): Factor => {
      const f = obj(x) ?? {};
      return { factor: code(f.factor), value: num(f.value), reason: code(f.reason) };
    }),
    why: code(d.why),
    whyNot: code(d.why_not),
  };
}

function parseRisk(v: unknown): Risk | null {
  const r = obj(v);
  if (!r) return null;
  return { riskClass: int(r.risk_class), reasons: codes(r.reasons) };
}

function parseCause(v: unknown): Cause | null {
  const c = obj(v);
  if (!c) return null;
  return {
    code: opt(c, 'code', code), status: code(c.status), level: code(c.level), confidence: num(c.confidence),
    sourceFamilies: codes(c.source_families),
  };
}

function parseChecks(v: unknown): Check[] | null {
  if (!Array.isArray(v)) return null;
  return v.map((x): Check => {
    const c = obj(x) ?? {};
    return { check: code(c.check), outcome: code(c.outcome), reason: code(c.reason) };
  });
}

function parseChange(x: unknown): Change {
  const c = obj(x) ?? {};
  return { kind: code(c.kind), target: code(c.target), effect: code(c.effect) };
}

function parseImpact(v: unknown): Impact | null {
  const i = obj(v);
  if (!i) return null;
  const out: Record<string, number | string | null> = {};
  for (const [k, x] of Object.entries(i)) {
    if (!code(k)) continue;
    if (Array.isArray(x)) out[k] = x.length; // dependants: router ids -> their number (never the ids)
    else out[k] = num(x) ?? code(x);
  }
  return out;
}

/**
 * Whether `verify.before` holds a measurement. The server leaves the whole
 * `verify` part out while it is empty (heal_model to_dict), so a missing part
 * is "no"; a part or a measurement of another shape is unknown (null).
 */
function parseHasBefore(raw: unknown): boolean | null {
  if (raw === undefined || raw === null) return false;
  const v = obj(raw);
  if (!v || v.before === undefined) return null;
  if (v.before === null) return false;
  const before = obj(v.before);
  return before ? Object.keys(before).length > 0 : null;
}

export function parseDetail(body: unknown): Detail {
  const b = obj(body);
  if (!b) throw invalidBody('body');
  const a = obj(b.action);
  const row = a ? parseRow(a) : null;
  if (!a || !row) throw invalidBody('action');
  // backup_ref / verification: missing is unknown, an explicit null is "none"
  const backup = opt(a, 'backup_ref', obj);
  const verification = opt(a, 'verification', obj);
  const rollback = obj(a.rollback);
  const execution = obj(a.execution);
  const action: RecordDetail = {
    ...row,
    cause: opt(a, 'cause', parseCause),
    decisionDetail: parseDecision(a.decision),
    risk: parseRisk(a.risk),
    history: arr(a.history).map((x): HistoryEntry => {
      const h = obj(x) ?? {};
      return { fromState: code(h.from_state), toState: code(h.to_state), ts: num(h.ts), actor: code(h.actor), reason: code(h.reason) };
    }),
    preflight: parseChecks(a.preflight),
    approvalStatus: code(obj(a.approval)?.status),
    approvalBindingHash: hash(obj(a.approval)?.binding_hash),
    approvalExpiresAt: num(obj(a.approval)?.expires_at),
    stateFingerprint: hash(a.state_fingerprint),
    params: Object.fromEntries(Object.entries(obj(a.params) ?? {}).filter(([k, v]) => code(k) && code(v)).map(([k, v]) => [k, v as string])),
    backupVersionId: backup ? opt(backup, 'version_id', code) : backup,
    backupReason: backup ? opt(backup, 'reason', code) : backup,
    expectedImpact: parseImpact(a.expected_impact),
    verificationResult: verification ? opt(verification, 'result', code) : verification,
    verificationChecks: verification ? parseChecks(verification.checks) : null,
    verifyStartedAt: num(obj(a.verify)?.started_at),
    verifyHasBefore: parseHasBefore(a.verify),
    rollbackMechanism: rollback ? code(rollback.mechanism) : null,
    rollbackStatement: rollback ? code(rollback.statement) : null,
    rollbackStatus: rollback ? code(rollback.status) : null,
    executionAttempt: execution ? int(execution.attempt_no) : null,
    callResult: execution ? code(execution.call_result) : null,
    components: optList(a, 'components', x => {
      const c = obj(x) ?? {};
      return { kind: code(c.kind), name: code(c.name) };
    }),
    plannedChanges: optList(a, 'planned_changes', parseChange),
    prerequisites: codes(a.prerequisites),
    playbookId: opt(a, 'playbook_id', code),
    playbookVersion: int(a.playbook_version),
  };
  return {
    generatedAt: num(b.generated_at), action, routerHold: opt(b, 'router_hold', parseHold), effectiveMode: code(b.effective_mode),
    neighboursToConfirm: parseNeighbours(b.neighbours_to_confirm),
  };
}

/**
 * `neighbours_to_confirm` of the detail route (docs 18.10): the list as sent,
 * or null when it is null, missing or broken in any entry (never a partial
 * list: the approval needs exactly the server's set). A name that is no plain
 * name (an address, an id) is shown as none.
 */
export function parseNeighbours(v: unknown): Neighbour[] | null {
  if (!Array.isArray(v) || v.length > NEIGHBOURS_MAX) return null;
  const out: Neighbour[] = [];
  for (const x of v) {
    const n = obj(x);
    if (!n || typeof n.token !== 'string' || !NEIGHBOUR_TOKEN_RE.test(n.token)) return null;
    if (!Object.prototype.hasOwnProperty.call(n, 'name') || (n.name !== null && typeof n.name !== 'string')) return null;
    if (out.some(o => o.token === n.token)) return null;
    const reasons = neighbourReasons(n);
    if (reasons === null) return null;
    out.push({ token: n.token, name: nameOf(n.name), reasons });
  }
  return out;
}

const NEIGHBOUR_REASONS: readonly NeighbourReason[] = ['dns', 'placement'];

/** `reasons` of one entry (docs 18.12): known codes, each once, sorted; missing (a server before 18.12): DNS only; anything else: null. */
function neighbourReasons(n: Record<string, unknown>): NeighbourReason[] | null {
  if (!Object.prototype.hasOwnProperty.call(n, 'reasons')) return ['dns'];
  const v = n.reasons;
  if (!Array.isArray(v) || v.length === 0) return null;
  const out: NeighbourReason[] = [];
  for (const r of v) {
    if (!NEIGHBOUR_REASONS.includes(r as NeighbourReason) || out.includes(r as NeighbourReason)) return null;
    out.push(r as NeighbourReason);
  }
  return NEIGHBOUR_REASONS.filter(r => out.includes(r));
}

function parseGate(v: unknown): Gate | null {
  const g = obj(v);
  if (!g) return null;
  return {
    permission: code(g.permission), effectiveMode: code(g.effective_mode), reasons: codes(g.reasons),
    allowlisted: bool(g.allowlisted), inRelease: bool(g.in_release), executableNow: bool(g.executable_now),
  };
}

function parseFacts(v: unknown): Facts | null {
  const f = obj(v);
  if (!f) return null;
  return { known: codes(f.known), unknown: codes(f.unknown) };
}

function parsePolicy(v: unknown): Policy | null {
  const p = obj(v);
  if (!p) return null;
  const score = obj(p.score);
  const risk = obj(p.risk);
  const rules = arr(p.rules).map(x => obj(x) ?? {});
  const rec = rules.find(r => r.code === 'recovery_statement');
  const recDetail = rec ? obj(rec.detail) : null;
  return {
    actionType: code(p.action_type),
    outcome: code(p.outcome),
    why: code(p.why),
    whyNot: code(p.why_not),
    refusal: code(p.refusal),
    writes: bool(p.writes),
    impact: parseImpact(p.impact),
    scoreTotal: score ? num(score.total) : null,
    contributions: arr(score?.contributions).map((x): Contribution => {
      const c = obj(x) ?? {};
      return { factor: code(c.factor), points: num(c.points), reason: code(c.reason) };
    }),
    riskClass: risk ? int(risk.risk_class) : null,
    riskReasons: risk ? codes(risk.reasons) : [],
    riskMissing: risk ? codes(risk.missing) : [],
    riskAssessed: risk ? bool(risk.assessed) : null,
    rules: rules.map((r): Rule => ({ code: code(r.code), outcome: code(r.outcome), blocking: bool(r.blocking) })),
    recovery: recDetail ? { rollback: code(recDetail.rollback), statement: code(recDetail.statement) } : null,
  };
}

function parseCandidate(v: unknown): Candidate | null {
  const c = obj(v);
  // only what the server labels as a candidate (heal_engine PolicyDecider._candidate)
  if (!c || c.label !== 'candidate') return null;
  return {
    actionType: code(c.action_type),
    playbookId: opt(c, 'playbook_id', code),
    playbookVersion: int(c.playbook_version),
    outcome: code(c.outcome),
    error: code(c.error),
    policy: parsePolicy(c.policy),
    gate: parseGate(c.gate),
    facts: parseFacts(c.facts),
    plannedChanges: optList(c, 'planned_changes', parseChange),
  };
}

function parseExplanation(v: unknown): Explanation | null {
  const e = obj(v);
  if (!e) return null;
  return { policy: parsePolicy(e.policy), gate: parseGate(e.gate), facts: parseFacts(e.facts), candidate: parseCandidate(e.candidate) };
}

function parsePlanPreflight(v: unknown): PlanPreflight | null {
  const p = obj(v);
  if (!p) return null;
  return {
    verdict: code(p.verdict),
    reason: code(p.reason),
    actionType: code(p.action_type),
    blocking: codes(p.blocking),
    checks: arr(p.checks).map((x): PlanCheck => {
      const c = obj(x) ?? {};
      return { check: code(c.check), status: code(c.status), critical: bool(c.critical), blocks: bool(c.blocks), reason: code(c.reason) };
    }),
  };
}

export function parsePlans(body: unknown): Plan[] {
  const b = obj(body);
  if (!b) throw invalidBody('body');
  if (!Array.isArray(b.plans)) throw invalidBody('plans');
  return b.plans.map((x): Plan => {
    const p = obj(x) ?? {};
    const rawBlockers = optList(p, 'blockers', code);
    const blockers = rawBlockers?.filter((c): c is string => c !== null);
    const rawBlockedBy = optList(p, 'blocked_by', code);
    const blockedBy = rawBlockedBy?.filter((c): c is string => c !== null);
    return {
      actionId: actionId(p.action_id),
      state: code(p.state),
      executable: bool(p.executable),
      blockers,
      blockersUnreadable: rawBlockers && blockers ? rawBlockers.length - blockers.length : 0,
      blockedBy,
      blockedByUnreadable: rawBlockedBy && blockedBy ? rawBlockedBy.length - blockedBy.length : 0,
      decision: parseDecision(p.decision),
      risk: parseRisk(p.risk),
      proposedActionType: code(p.proposed_action_type),
      plannedChanges: optList(p, 'planned_changes', parseChange),
      explanation: parseExplanation(p.explanation),
      preflight: opt(p, 'preflight', parsePlanPreflight),
    };
  });
}

export function parseSettings(body: unknown): Settings {
  const b = obj(body);
  if (!b) throw invalidBody('body');
  const s = obj(b.settings);
  if (!s) throw invalidBody('settings');
  const fixed = obj(b.limits) ?? {};
  const limits: Record<string, number> = {};
  for (const [k, v] of Object.entries(obj(s.limits) ?? {})) {
    const n = num(v);
    if (code(k) && n !== null) limits[k] = n;
  }
  const routers: Record<string, RouterSetting> = {};
  for (const [rid, v] of Object.entries(obj(s.routers) ?? {})) {
    const r = obj(v);
    if (!routerId(rid) || !r) continue;
    routers[rid] = {
      mode: code(r.mode),
      allowlist: arr(r.allowlist).map(x => {
        const e = obj(x) ?? {};
        return { actionType: code(e.action_type), maxRisk: int(e.max_risk) };
      }),
    };
  }
  return {
    generatedAt: num(b.generated_at),
    moduleSwitch: bool(b.module_switch),
    enabled: bool(s.enabled),
    limits,
    retentionS: num(fixed.terminal_retention_s),
    maxActions: int(fixed.max_actions),
    routers,
  };
}

// ── Texts of codes ───────────────────────────────────────────────────────

/** A code with a value (`capability_unavailable:ubus`, `identity_shared` …) by the pattern rules; null: no rule. */
export function patternText(c: string): string | null {
  for (const p of REASON_PATTERNS) {
    if (c.length > p.prefix.length + p.suffix.length && c.startsWith(p.prefix) && c.endsWith(p.suffix)) {
      const middle = c.slice(p.prefix.length, c.length - p.suffix.length);
      return p.text(FACT_TEXT[middle] ?? MODE_TEXT[middle] ?? middle);
    }
  }
  return null;
}

/** The German text of a reason code; an unknown code is shown raw, never hidden. */
export function reasonText(c: string | null | undefined): string {
  if (!c) return UNKNOWN;
  return REASON_TEXT[c] ?? patternText(c) ?? c;
}

/**
 * A code in a ROUTE ANSWER (error code, 400 reason, write result): the
 * route's own meaning first (``unknown_action`` there is "this record does
 * not exist any more", not "not in the catalog"), then the reason table.
 */
export function routeText(c: string | null | undefined): string {
  if (!c) return UNKNOWN;
  return ROUTE_TEXT[c] ?? reasonText(c);
}

/** The name of a preflight check (heal_preflight.PREFLIGHT_CHECK_IDS). */
export const checkIdText = (c: string | null | undefined) => (c ? CHECK_ID_TEXT[c] ?? reasonText(c) : UNKNOWN);
/** Escalation kinds and breaker phases. */
export const escalationText = (c: string | null | undefined) => (c ? ESCALATION_TEXT[c] ?? reasonText(c) : UNKNOWN);

function label(table: Readonly<Record<string, string>>, c: string | null | undefined): string {
  if (!c) return UNKNOWN;
  return table[c] ?? c;
}

export const stateText = (c: string | null | undefined) => label(STATE_TEXT, c);
export const modeText = (c: string | null | undefined) => label(MODE_TEXT, c);
export const outcomeText = (c: string | null | undefined) => label(OUTCOME_TEXT, c);
export const actorText = (c: string | null | undefined) => label(ACTOR_TEXT, c);
export const permissionText = (c: string | null | undefined) => label(PERMISSION_TEXT, c);
export const actionText = (c: string | null | undefined) => label(ACTION_TEXT, c);
export const playbookText = (c: string | null | undefined) => label(PLAYBOOK_TEXT, c);
export const incidentText = (c: string | null | undefined) => label(INCIDENT_TEXT, c);
export const factText = (c: string | null | undefined) => label(FACT_TEXT, c);
export const familyText = (c: string | null | undefined) => label(FAMILY_TEXT, c);
export const componentText = (c: string | null | undefined) => label(COMPONENT_TEXT, c);
export const checkText = (c: string | null | undefined) => label(CHECK_TEXT, c);
export const checkStatusText = (c: string | null | undefined) => label(CHECK_STATUS_TEXT, c);
export const approvalText = (c: string | null | undefined) => label(APPROVAL_TEXT, c);
export const verificationText = (c: string | null | undefined) => label(VERIFICATION_TEXT, c);
export const rollbackStatusText = (c: string | null | undefined) => label(ROLLBACK_STATUS_TEXT, c);
export const rollbackMechanismText = (c: string | null | undefined) => label(ROLLBACK_MECHANISM_TEXT, c);
export const causeLevelText = (c: string | null | undefined) => label(CAUSE_LEVEL_TEXT, c);
export const causeStatusText = (c: string | null | undefined) => label(CAUSE_STATUS_TEXT, c);

/** A cause code of Network Intelligence: missing (undefined) is unknown, an explicit null says "none". */
export function causeText(c: Opt<string>): string {
  if (c === undefined) return UNKNOWN;
  if (!c) return 'keine Ursache gemeldet';
  return CAUSE_TEXT[c] ?? c;
}

/** A router by the panel's label for Core router ids ("Router 111111"), when no name is known. */
export function routerText(id: string | null | undefined): string {
  return id ? routerLabel(id) : 'Router unbekannt';
}

/** A router by its name from the overview (device or entry title), else by its short label. */
export function routerName(id: string | null | undefined, ov: Overview | null | undefined): string {
  const row = id ? ov?.routers?.find(r => r.routerId === id) : undefined;
  return row?.name ?? routerText(id);
}

export type Tone = 'info' | 'warn' | 'critical' | 'muted' | 'ok';

export function riskView(cls: number | null | undefined): { label: string; tone: Tone } {
  if (cls === null || cls === undefined || !(cls in RISK_TEXT)) return { label: 'Risiko unbekannt', tone: 'muted' };
  return { label: RISK_TEXT[cls], tone: cls === 0 ? 'info' : cls === 1 ? 'info' : cls === 2 ? 'warn' : 'critical' };
}

export function stateView(state: string | null | undefined): { label: string; tone: Tone } {
  const text = stateText(state);
  switch (state) {
    case 'resolved': return { label: text, tone: 'ok' };
    case 'failed': case 'escalated': case 'manual_recovery_required': case 'rolled_back': return { label: text, tone: 'critical' };
    case 'waiting_approval': case 'verifying': case 'executing': case 'rollback_pending': case 'rolling_back':
      return { label: text, tone: 'warn' };
    case 'cancelled': case 'rejected': return { label: text, tone: 'muted' };
    case 'detected': case 'analyzed': case 'proposed': case 'preflight': case 'approved': return { label: text, tone: 'info' };
    default: return { label: text, tone: 'muted' };
  }
}

export function outcomeView(outcome: string | null | undefined): { label: string; tone: Tone } {
  const text = outcomeText(outcome);
  switch (outcome) {
    case 'recommended': return { label: text, tone: 'info' };
    case 'requires_approval': return { label: text, tone: 'warn' };
    case 'not_safe': return { label: text, tone: 'critical' };
    default: return { label: text, tone: 'muted' };
  }
}

/** Verdict of a whole preflight (heal_preflight.Verdict); anything else is unknown, never ok. */
export function preflightVerdictView(verdict: string | null | undefined): { label: string; tone: Tone; mark: string } {
  switch (verdict) {
    case 'clear': return { label: 'nichts sperrt', tone: 'ok', mark: '✓' };
    case 'blocked': return { label: 'gesperrt', tone: 'critical', mark: '✗' };
    default: return checkStatusView(verdict);
  }
}

/** The status of a preflight check: never only a colour, and "unknown" is never green. */
export function checkStatusView(status: string | null | undefined): { label: string; tone: Tone; mark: string } {
  const text = checkStatusText(status);
  switch (status) {
    case 'pass': return { label: text, tone: 'ok', mark: '✓' };
    case 'fail': return { label: text, tone: 'critical', mark: '✗' };
    case 'not_applicable': return { label: text, tone: 'muted', mark: '–' };
    default: return { label: status ? text : UNKNOWN, tone: 'warn', mark: '?' };
  }
}

/** The result of a verification: only "resolved" is green; unknown is a warning, never calm. */
export function verificationView(result: string | null | undefined): { label: string; tone: Tone } {
  const text = verificationText(result);
  switch (result) {
    case 'resolved': return { label: text, tone: 'ok' };
    case 'partial': case 'not_resolved': case 'new_fault': return { label: text, tone: 'critical' };
    default: return { label: result ? text : UNKNOWN, tone: 'warn' };
  }
}

// ── The delivery latch and who may change something ──────────────────────

/** The latch is open AND the write path is built in: only then is anything offered (a missing value is shut). */
export function isReleased(ov: Overview | null | undefined): boolean {
  return ov?.writePathReleased === true && ov.writePath === true;
}

/**
 * May this reader see a control that changes something? Only with an open
 * latch, as an administrator (Home Assistant's user AND the server's
 * viewer), with a login session, and with a writing client at hand. Every
 * missing piece says no.
 */
export function controlsAllowed(ov: Overview | null | undefined, isAdmin: boolean, hasWriter: boolean): boolean {
  return hasWriter && isAdmin && isReleased(ov) && ov?.viewer?.admin === true && ov.viewer.session === true;
}

/** Records that need a person: MANUAL_RECOVERY_REQUIRED (count from the overview; null: unknown). */
export function manualCount(ov: Overview | null | undefined): number | null {
  if (!ov) return null;
  const n = ov.counts.byState.manual_recovery_required;
  return n === undefined ? null : n;
}

/** What an approved action does on the router, in words (for the approval dialog). */
export const STATIC_DNS_TEXT =
  'Kein Gerät hat seine Adresse von diesem Router. Ein Gerät, in dem er von Hand als DNS-Server eingetragen ist, sieht Home Assistant nicht; es wäre während des Neustarts kurz ohne Namensauflösung.';

/** "0 clients use the service" is counted from DHCP leases: a hand-made DNS entry stays unseen. */
export function staticDnsHint(a: Pick<RecordDetail, 'actionType' | 'params' | 'expectedImpact'>): boolean {
  return a.actionType === 'service.restart' && a.params.service === 'dnsmasq' && a.expectedImpact?.clients_on_component === 0;
}

export function whatHappensText(actionType: string | null | undefined, params: Readonly<Record<string, string>>): string {
  switch (actionType) {
    case 'service.restart':
      return params.service
        ? `Der Dienst „${params.service}“ wird auf dem Router neu gestartet. Er lädt dabei seine gespeicherte Konfiguration; Clients können für einige Sekunden ohne diesen Dienst sein.`
        : 'Ein Dienst wird auf dem Router neu gestartet (welcher, nennt der Server nicht).';
    case 'wifi.radio_restart':
      return 'Ein Funkmodul wird neu gestartet; WLAN-Clients darauf werden kurz getrennt.';
    case 'interface.cycle':
      return 'Eine Schnittstelle wird ab- und wieder angeschaltet; Verbindungen darüber werden kurz getrennt.';
    case 'router.reboot':
      return 'Der Router wird neu gestartet; alles an ihm ist für einige Minuten getrennt.';
    default:
      return `${actionText(actionType)} wird auf dem Router ausgeführt.`;
  }
}

/** The backup line of a record: a version, the server's reason why there is none, or unknown. */
export function backupText(versionId: Opt<string>, reason: Opt<string>): string {
  if (typeof versionId === 'string') return `Sicherung ${versionId}`;
  if (reason === 'not_available') return 'Keine Sicherung verfügbar.';
  if (typeof reason === 'string') return reasonText(reason);
  if (versionId === null && reason === null) return 'Keine Sicherung verknüpft.';
  return `${UNKNOWN} (nicht in der Antwort)`;
}

export const NO_ROLLBACK_TEXT =
  'Es gibt keinen Rollback: Geht etwas schief, hilft nur Handarbeit am Router. Self-Healing prüft danach nach und sperrt den Router, wenn das Ergebnis unklar ist.';
export const ACK_LABEL = 'Die gespeicherte Konfiguration ist die laufende';
export const ACK_HINT =
  'Ein Neustart lädt die gespeicherte Konfiguration. Wurde am Router etwas geändert und nicht gespeichert, geht es verloren – deshalb diese Bestätigung.';

/** The text of one router box in the approval dialog (docs 18.10, 18.12): one sentence per reason. */
export function neighbourAckText(n: Neighbour): string {
  const who = n.name !== null ? `Router „${n.name}“` : `Ein Router ohne anzeigbaren Namen (Kennung ${n.token.slice(0, 6)}…)`;
  const reasons = n.reasons ?? ['dns'];
  const parts: string[] = [];
  if (reasons.includes('placement')) parts.push('hängt nicht hinter diesem Router');
  if (reasons.includes('dns')) {
    parts.push('ist abgeschaltet oder nutzt die Adresse dieses Routers weder selbst als DNS noch verteilt er sie an seine Geräte');
  }
  return `${who} ${parts.join(', und er ')}.`;
}
/** The legend over the boxes: by the reasons in the list. */
export function neighboursTitle(list: readonly Neighbour[]): string {
  const dns = list.some(n => (n.reasons ?? ['dns']).includes('dns'));
  const placement = list.some(n => (n.reasons ?? []).includes('placement'));
  if (dns && placement) return NEIGHBOURS_BOTH_TITLE;
  return placement ? PLACEMENT_TITLE : NEIGHBOURS_TITLE;
}
export const NEIGHBOURS_TITLE = 'Router ohne aktuelle Daten in Home Assistant – bitte jeden einzeln bestätigen:';
export const PLACEMENT_TITLE = 'Router, die auch hinter diesem Router hängen könnten – bitte jeden einzeln bestätigen:';
export const NEIGHBOURS_BOTH_TITLE = 'Router, deren Lage oder Zustand du vor der Freigabe bestätigst – bitte jeden einzeln:';
export const PLACEMENT_HINT =
  'Die Zahl der Router hinter diesem Router ist nur ein Mindestwert: Diese Router haben keinen Platz im Router-Baum oder hängen nur abgeleitet (nicht beobachtet) darin. Hängt einer doch dahinter, verliert er während der Aktion seine Verbindung.';
export const NEIGHBOURS_HINT =
  'Home Assistant kennt von diesen Routern gerade nichts Aktuelles (abgeschaltet, nicht geladen oder seit mindestens 30 Minuten nicht erreichbar; dann zeigten ihre letzten Daten keine Nutzung). Nutzt einer davon das DNS dieses Routers, wäre er während des Neustarts ohne Namensauflösung.';
export const NEIGHBOURS_UNKNOWN_TEXT =
  'Welche Router zu bestätigen sind, ist gerade nicht lesbar. Freigeben ist erst möglich, wenn die Liste wieder lesbar ist: bitte den Dialog schließen und neu laden.';

export const MANUAL_TITLE = 'Wiederherstellung von Hand nötig';
export function manualText(n: number): string {
  return n === 1
    ? '1 Vorgang endete ohne sicheres Ergebnis. Self-Healing weiß nicht, ob der Router wieder in Ordnung ist: bitte den Router selbst prüfen. Er bleibt gesperrt, bis ein Administrator die Sperre aufhebt.'
    : `${n} Vorgänge endeten ohne sicheres Ergebnis. Self-Healing weiß nicht, ob die Router wieder in Ordnung sind: bitte die Router selbst prüfen. Sie bleiben gesperrt, bis ein Administrator die Sperre aufhebt.`;
}

/** Yes, no, or unknown (never "no" for a missing value). */
export function yesNo(v: boolean | null | undefined): string {
  return v === true ? 'ja' : v === false ? 'nein' : UNKNOWN;
}

export function countText(n: number | null | undefined): string {
  return n === null || n === undefined ? UNKNOWN : String(n);
}

// ── Time ─────────────────────────────────────────────────────────────────

const pad = (n: number) => String(n).padStart(2, '0');

/** "TT.MM.JJJJ, HH:MM:SS" local; unknown says so. */
export function timeText(ts: number | null | undefined): string {
  if (ts === null || ts === undefined || !Number.isFinite(ts) || ts <= 0) return UNKNOWN;
  const d = new Date(ts * 1000);
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}, ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function isoUtc(ts: number | null | undefined): string | undefined {
  if (ts === null || ts === undefined || !Number.isFinite(ts) || ts <= 0) return undefined;
  return new Date(ts * 1000).toISOString();
}

export function standText(ts: number | null | undefined): string {
  return `Stand ${timeText(ts)}`;
}

/** A span of seconds in words ("45 min", "3 h 5 min", "2 Tage"). */
export function durationText(s: number | null | undefined): string {
  if (s === null || s === undefined || !Number.isFinite(s) || s < 0) return UNKNOWN;
  if (s < 60) return `${Math.round(s)} s`;
  const min = Math.round(s / 60);
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  if (h < 48) return min % 60 ? `${h} h ${min % 60} min` : `${h} h`;
  return `${Math.round(h / 24)} Tage`;
}

// ── Holds, pause, modes ──────────────────────────────────────────────────

export function holdEndText(hold: Hold): string {
  if (hold.noEnd === true) return 'ohne Ende – nur ein Administrator hebt sie auf';
  if (hold.remainingS !== null) return `endet in ${durationText(hold.remainingS)}`;
  return 'Ende unbekannt';
}

/** "<reason> – <end>" of a hold. */
export function holdText(hold: Hold): string {
  return `${reasonText(hold.reason)} – ${holdEndText(hold)}`;
}

/** Why the effective mode differs from the configured one (only what the server says). */
export function modeWhy(r: RouterRow, ov: Overview): string | null {
  if (r.configuredMode === null || r.effectiveMode === null || r.configuredMode === r.effectiveMode) return null;
  const why: string[] = [];
  if (ov.status === 'module_disabled') why.push('Modul ausgeschaltet');
  if (r.held === true) why.push('Router gesperrt');
  if (ov.fleet.paused === true) why.push('Flotte pausiert');
  if (ov.fleet.held === true) why.push('Flotte gesperrt');
  return why.length ? why.join(', ') : 'Grund vom Server nicht genannt';
}

// ── Overview tiles (from the state counts; unknown when a state is missing) ──

export interface Tile {
  id: string;
  label: string;
  value: number | null;
  /** Shown under the number (unknown values carry their reason). */
  note: string;
}

function sumOf(byState: Readonly<Record<string, number>>, states: readonly string[]): number | null {
  let sum = 0;
  for (const s of states) {
    if (!(s in byState)) return null;
    sum += byState[s];
  }
  return sum;
}

export function tiles(ov: Overview): Tile[] {
  const by = ov.counts.byState;
  const missing = 'Zahl vom Server nicht geliefert';
  const t = (id: string, lbl: string, states: readonly string[], note: string): Tile => {
    const value = sumOf(by, states);
    return { id, label: lbl, value, note: value === null ? missing : note };
  };
  return [
    { id: 'open', label: 'Offene Datensätze', value: ov.counts.open, note: ov.counts.open === null ? missing : 'noch nicht abgeschlossen' },
    t('active', 'Laufende Reparaturen', ['executing', 'verifying', 'rollback_pending', 'rolling_back'], 'werden ausgeführt oder nachgeprüft'),
    t('waiting', 'Wartende Freigaben', ['waiting_approval'], 'warten auf einen Administrator'),
    t('resolved', 'Erfolgreiche Reparaturen', ['resolved'], 'behoben und nachgeprüft'),
    t('failed', 'Fehlgeschlagene Reparaturen', ['failed', 'escalated', 'manual_recovery_required', 'rolled_back'], 'fehlgeschlagen, eskaliert oder von Hand'),
    t('closed', 'Ohne Aktion abgeschlossen', ['cancelled', 'rejected'], 'Vorfall vorbei oder abgelehnt'),
    { id: 'blocked', label: 'Blockierte riskante Aktionen', value: null, note: BLOCKED_RISKY_UNKNOWN },
  ];
}

export interface StateSummary {
  /** The states with a count above zero, in the model's order. */
  counts: { state: string; n: number }[];
  /** True only when every one of the 17 states was read: then "alle anderen: 0" is true. */
  complete: boolean;
  /** States of the model the answer did not give a readable count for (unknown, never 0). */
  unknown: string[];
  /** Entries of by_state that could not be read. */
  unreadable: number;
}

/** What the line "Nach Zustand" may say: counted, complete or not, and what is unknown. */
export function stateSummary(ov: Overview): StateSummary {
  const by = ov.counts.byState;
  const unknown = ALL_STATES.filter(s => !(s in by));
  return { counts: stateCounts(ov), complete: unknown.length === 0, unknown, unreadable: ov.counts.byStateUnreadable };
}

/** The states with a count above zero, in the model's order (the rest is listed as 0 in one line). */
export function stateCounts(ov: Overview): { state: string; n: number }[] {
  return ALL_STATES.filter(s => (ov.counts.byState[s] ?? 0) > 0).map(s => ({ state: s, n: ov.counts.byState[s] }));
}

/** States the server counted that this tab does not know: raw code and count, also a 0 (never dropped). */
export function unknownStates(ov: Overview): { state: string; n: number }[] {
  return Object.entries(ov.counts.byState)
    .filter(([s]) => !ALL_STATES.includes(s))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([state, n]) => ({ state, n }));
}

/** An overview status this tab does not know ('on', 'module_disabled'): shown raw. */
export function unknownStatus(ov: Overview): string | null {
  return ov.status !== null && !KNOWN_STATUS.includes(ov.status) ? ov.status : null;
}

/** A mode other than "observe" (an unknown one too): the tab says nothing runs anyway. */
export function needsModeNote(mode: string | null | undefined): boolean {
  return !!mode && mode !== 'observe';
}

// ── Records: filters and the list ────────────────────────────────────────

export type ListFilter = 'open' | 'closed' | 'all';

export interface ListFilters {
  show: ListFilter;
  routerId: string | null;
}

export const DEFAULT_LIST_FILTERS: ListFilters = { show: 'all', routerId: null };

export function isOpen(row: ActionRow): boolean | null {
  if (row.terminal !== null) return !row.terminal;
  return row.state ? OPEN_STATES.includes(row.state) : null;
}

export function filterRows(rows: readonly ActionRow[], f: ListFilters): ActionRow[] {
  return rows.filter(r => {
    if (f.routerId && r.routerId !== f.routerId) return false;
    if (f.show === 'all') return true;
    const open = isOpen(r);
    return f.show === 'open' ? open === true : open === false;
  });
}

export function routerIdsOf(rows: readonly ActionRow[], ov: Overview | null): string[] {
  const ids = new Set<string>();
  for (const r of ov?.routers ?? []) ids.add(r.routerId);
  for (const r of rows) if (r.routerId) ids.add(r.routerId);
  return [...ids].sort((a, b) => routerText(a).localeCompare(routerText(b), 'de') || a.localeCompare(b));
}

/** "Die neuesten 200 von 340." when the server holds more than it sent (and the numbers fit together). */
export function cutText(list: ActionList): string | null {
  if (list.total === null || list.total <= list.actions.length || listMismatch(list)) return null;
  return `Angezeigt werden die neuesten ${list.actions.length} von ${list.total} Datensätzen.`;
}

/** The empty state ("Noch nichts beobachtet") only for a total of 0 and no row at all. */
export function isEmptyList(list: ActionList): boolean {
  return list.total === 0 && list.received === 0;
}

function listMismatch(list: ActionList): boolean {
  if (list.total === null) return false;
  const expected = Math.max(0, Math.min(list.total - (list.offset ?? 0), list.limit ?? Number.POSITIVE_INFINITY));
  return list.received !== expected;
}

/** What does not fit in a list answer, said plainly (dropped rows, a total that does not match the rows). */
export function listNotes(list: ActionList): string[] {
  const notes: string[] = [];
  if (list.unreadable > 0) {
    notes.push(list.unreadable === 1
      ? '1 Datensatz nicht lesbar (in der Antwort, aber ohne gültige Kennung oder Form; er wird nicht angezeigt).'
      : `${list.unreadable} Datensätze nicht lesbar (in der Antwort, aber ohne gültige Kennung oder Form; sie werden nicht angezeigt).`);
  }
  if (list.total === null) {
    notes.push('Die Antwort nennt keine Gesamtzahl der Datensätze – ob es weitere gibt, ist unbekannt.');
  } else if (listMismatch(list)) {
    notes.push(`Die Antwort passt nicht zusammen: Der Server meldet ${list.total} Datensätze, geliefert wurden ${list.received}.`);
  }
  return notes;
}

// ── Explanation helpers ──────────────────────────────────────────────────

/** Score 0..1 of a record or plan as "17 von 100". */
export function scoreText(score: number | null | undefined): string {
  if (score === null || score === undefined || !Number.isFinite(score)) return UNKNOWN;
  return `${Math.round(score * 100)} von 100`;
}

export function pointsText(points: number | null | undefined): string {
  if (points === null || points === undefined || !Number.isFinite(points)) return UNKNOWN;
  return points > 0 ? `+${points}` : String(points);
}

/** "dnsmasq · Dienst · Dienst neu starten". */
export function changeText(c: Change): string {
  return [componentText(c.kind), c.target ?? UNKNOWN, actionText(c.effect)].join(' · ');
}

export function impactLines(impact: Impact | null): { key: string; label: string; value: string }[] {
  if (!impact) return [];
  return Object.entries(impact).map(([k, v]) => {
    let value: string;
    if (v === null) value = UNKNOWN;
    else if (k === 'est_outage_s' && typeof v === 'number') value = durationText(v);
    else if (k === 'disruption' && typeof v === 'string') value = DISRUPTION_TEXT[v] ?? v;
    else value = String(v);
    return { key: k, label: IMPACT_TEXT[k] ?? k, value };
  });
}

/** Codes of a decision line in the order they explain it (why, why not, refusal). */
export function whyCodes(d: { why: string | null; whyNot: string | null; refusal?: string | null }): string[] {
  return [d.why, d.whyNot, d.refusal ?? null].filter((c): c is string => !!c);
}

// ── Polling ──────────────────────────────────────────────────────────────

/** At most every 60 s (the other tabs' rule), only while the page is visible; never while off or forbidden. */
export function shouldPoll(a: { visible: boolean; lastMs: number | null; nowMs: number; stopped: boolean }): boolean {
  if (a.stopped) return false;
  return shouldFetch({ visible: a.visible, lastMs: a.lastMs, nowMs: a.nowMs, intervalMs: POLL_MIN_MS });
}

/**
 * What stops the execution of a waiting approval anyway (C2-H): the plan's
 * ``blocked_by`` plus what the overview says about the record's router
 * (its hold, the fleet's hold and pause, an open breaker of the action).
 * Unique codes in a fixed order; [] only when nothing is known to stop it.
 * Without the plan nothing is known: ``plan_unknown`` (review of C2-H, P3-3).
 * The server decides in the end; this only keeps the tab from offering a
 * button that is refused anyway.
 */
export function executionStoppers(
  plan: { blockedBy?: string[] } | null | undefined,
  record: { routerId: string | null; actionType: string | null },
  ov: Overview | null,
): string[] {
  const out = new Set<string>(plan ? (plan.blockedBy ?? []) : ['plan_unknown']);
  const row = ov?.routers?.find(r => r.routerId === record.routerId) ?? null;
  if (row?.held === true) out.add('router_held');
  if (ov?.fleet.held === true) out.add('fleet_held');
  if (ov?.fleet.paused === true || ov?.escalation?.fleet.paused === true) out.add('fleet_paused');
  for (const i of ov?.escalation?.items ?? []) {
    if (i.kind === 'breaker_open' && i.routerId === record.routerId && i.actionType === record.actionType) out.add('breaker_open');
  }
  return [...out];
}

/** The states the engine still plans in (heal_engine `_CLOSABLE`). */
const PLANNING_STATES: ReadonlySet<string> = new Set(['detected', 'analyzed', 'proposed']);

/**
 * What "Was würde blockieren" lists. While the record is planned: every
 * blocker. Later (waiting for approval, running, ended) the plan always names
 * `not_in_planning` and `nothing_executable`, which stop nothing there: only
 * `blocked_by`. An unknown state shows every blocker.
 */
export function blockersView(
  plan: Pick<Plan, 'state' | 'blockers' | 'blockersUnreadable' | 'blockedBy' | 'blockedByUnreadable'>,
  recordState: string | null,
): { planning: boolean; codes: string[] | undefined; unreadable: number } {
  const state = plan.state ?? recordState;
  const planning = state === null || !ALL_STATES.includes(state) || PLANNING_STATES.has(state);
  return planning
    ? { planning, codes: plan.blockers, unreadable: plan.blockersUnreadable }
    : { planning, codes: plan.blockedBy, unreadable: plan.blockedByUnreadable };
}

// ── The running verification ─────────────────────────────────────────────

/** heal_verify.VERIFY_SETTLE_S (tests/test_sh_panel_verifying.py keeps them equal). */
export const VERIFY_SETTLE_S = 600;
/** The safety clock counts as different from the wall clock beyond this. */
const CLOCK_DIFFERS_S = 60;

export interface VerifyingView {
  /** Wall time of the step into `verifying`. */
  startedAt: number | null;
  /** `verify.started_at` when it is not the same time (safety clock). */
  safetyStartedAt: number | null;
  /** `verify.started_at` is set; if not, the engine starts the window at its next look. */
  windowOpen: boolean;
  hasBefore: boolean | null;
  /** Wall time of the earliest regular verdict; null: not known, or no comparison is possible. */
  earliestAt: number | null;
}

/**
 * A record in `verifying` (null: any other state). Its `verification` stays
 * empty until the final verdict, so the tab says what is known instead. The
 * earliest verdict is counted from the wall time in the history, not from
 * `verify.started_at`: that one is on the safety clock, which stands still
 * for most of a downtime of Home Assistant and may lie days behind.
 */
export function verifyingView(
  a: Pick<RecordDetail, 'state' | 'history' | 'verifyStartedAt' | 'verifyHasBefore'>,
): VerifyingView | null {
  if (a.state !== 'verifying') return null;
  const startedAt = a.history.filter(x => x.toState === 'verifying').pop()?.ts ?? null;
  const safe = a.verifyStartedAt;
  const windowOpen = safe !== null;
  return {
    startedAt,
    safetyStartedAt: safe !== null && (startedAt === null || Math.abs(safe - startedAt) > CLOCK_DIFFERS_S) ? safe : null,
    windowOpen,
    hasBefore: a.verifyHasBefore,
    earliestAt: windowOpen && startedAt !== null && a.verifyHasBefore !== false ? startedAt + VERIFY_SETTLE_S : null,
  };
}

// ── After "Vorabprüfung starten" ─────────────────────────────────────────

/** The record is checked in the background (state ``preflight``): the tab asks again this often … */
export const PREFLIGHT_FOLLOW_MS = 2_000;
/** … for at most this long after the record was first seen in that state. */
export const PREFLIGHT_FOLLOW_MAX_MS = 120_000;

/** Load the record again soon: it is still in the preflight and the follow time is not over. */
export function followPreflight(a: { state: string | null; sinceMs: number | null; nowMs: number }): boolean {
  return a.state === 'preflight' && a.sinceMs !== null && a.nowMs - a.sinceMs < PREFLIGHT_FOLLOW_MAX_MS;
}

/**
 * The record ended because its first preflight blocked (cancelled,
 * ``preflight_blocked``): the checks that did not pass, as stored by the
 * server (from the release after 1.59.7; older records keep none: ``checks`` empty). null:
 * not that case.
 */
export function preflightBlockedView(
  a: { state: string | null; history: HistoryEntry[]; preflight: Check[] | null },
): { checks: Check[] } | null {
  if (a.state !== 'cancelled') return null;
  const last = a.history.length ? a.history[a.history.length - 1] : null;
  if (!last || last.reason !== 'preflight_blocked') return null;
  // the missing approval is expected at the first preflight and never blocks it
  return {
    checks: (a.preflight ?? []).filter(
      c => c.outcome !== 'pass' && !(c.check === 'approval_valid' && c.reason === 'no_approval'),
    ),
  };
}
