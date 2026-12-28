/**
 * channelPlanLogic.ts — pure logic of the "Kanalplan" section (1.59.12).
 *
 * Reads the answer of `GET …/enterprise/wifi/channel_plan`: the fleet channel
 * plan the backend computes from the normal poll (with WiFi RF on or off),
 * the same evaluation as the Home Assistant repair "WLAN-Kanalkonflikte".
 * Shows avoidable and unavoidable conflicts, proven mesh pairs and a channel
 * suggestion per band with the width alternative. Since 1.59.13 a single
 * pair is never called unavoidable: a band is at its minimum or not, and a
 * pair is resolved by the suggestion or remains in it. Display only: there is no
 * apply button; only the automatic channel choice (wifi_tune_engine.py) changes one. Everything
 * unknown stays unknown (never 0, never green).
 */

import { DASH, bandLabel, fmtNum, scrub } from './wifiLogic.ts';

export const CHANNEL_PLAN_TITLE = 'Kanalplan';
export const PLAN_COMPUTED =
  'Errechnet aus den eigenen Funkmodulen, nicht gemessen. Nachbarnetze sind nicht berücksichtigt. '
  + 'Dieser Plan ändert nichts. Kanäle stellt nur die automatische Kanalwahl um, und nur, wenn ein Administrator sie eingeschaltet hat.';
export const PLAN_UNVERIFIED = 'ungeprüft, erlaubte Kanäle des Geräts unbekannt';
export const PLAN_DFS =
  'DFS – kein sicherer Kanal: Radarerkennung, der Router muss den Kanal bei Radar verlassen und vor dem Senden warten';
export const PLAN_NOT_EXACT = 'Suche abgebrochen: bester gefundener Plan, kein bewiesenes Minimum';

export interface PlanRadio {
  router: string;
  radio: string;
  channelNow: number | null;
  widthNow: number | null;
  channel: number | null;
  width: number | null;
  changed: boolean;
  dfs: boolean;
  allowedKnown: boolean;
}

export interface PlanSuggestion {
  conflicts: number | null;
  exact: boolean;
  verified: boolean;
  widthMhz: number | null;
  radios: PlanRadio[];
}

export interface PlanBand {
  band: string;
  conflicts: number | null;
  minimum: number | null;
  unavoidable: number | null;
  avoidable: number | null;
  exact: boolean;
  /** Why a band with conflicts has no proven minimum (null: proven or none). */
  minimumUnknown: 'search_budget' | 'no_search' | null;
  /** Conflicts the shown suggestion leaves (all of them without one). */
  left: number | null;
  /** Pairs of today the suggestion resolves / adds (lines as in the issue). */
  resolved: string[];
  added: string[];
  verified: boolean;
  suggestion: PlanSuggestion | null;
  widthVariant: PlanSuggestion | null;
}

export interface PlanFinding {
  type: string;
  band: string;
  radios: string[];
  /** The whole band is at its proven minimum (null: no conflict finding). */
  bandAtMinimum: boolean | null;
  inSuggestion: 'resolved' | 'remains' | null;
  rfDowngraded: boolean;
}

export interface ChannelPlan {
  conflicts: number | null;
  avoidable: number | null;
  unavoidable: number | null;
  bands: PlanBand[];
  findings: PlanFinding[];
  meshPairs: string[][];
}

type Obj = Record<string, unknown>;

function obj(v: unknown): Obj | null {
  return v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : null;
}
function objList(v: unknown): Obj[] {
  return Array.isArray(v) ? v.map(obj).filter((x): x is Obj => x !== null) : [];
}
function text(v: unknown): string {
  return typeof v === 'string' && v !== '' ? scrub(v) : DASH;
}
function count(v: unknown): number | null {
  return typeof v === 'number' && Number.isInteger(v) && v >= 0 ? v : null;
}
function chan(v: unknown): number | null {
  return typeof v === 'number' && Number.isInteger(v) && v > 0 ? v : null;
}

function radioName(o: Obj): string {
  return `${text(o.router)} ${text(o.radio)}`;
}

function radioLine(r: Obj): string {
  return `${radioName(r)} Kanal ${fmtNum(chan(r.channel))}/${fmtNum(chan(r.width_mhz))} MHz`;
}

/** "Gleicher Kanal: a phy1 Kanal 36/80 MHz + b phy1 …" of a plain finding. */
function findingLine(f: Obj): string {
  const kind = typeof f.type === 'string' ? (FINDING_TEXT[f.type] ?? scrub(f.type)) : DASH;
  return `${kind}: ${objList(f.radios).map(radioLine).join(' + ') || DASH}`;
}

function parseRadio(o: Obj): PlanRadio {
  return {
    router: text(o.router),
    radio: text(o.radio),
    channelNow: chan(o.channel_now),
    widthNow: chan(o.width_now),
    channel: chan(o.channel),
    width: chan(o.width_mhz),
    changed: o.changed === true,
    // anything but an explicit false is not shown as safe
    dfs: o.dfs !== false,
    allowedKnown: o.allowed_known === true,
  };
}

function parseSuggestion(v: unknown): PlanSuggestion | null {
  const o = obj(v);
  if (!o) return null;
  return {
    conflicts: count(o.conflicts),
    exact: o.exact === true,
    verified: o.verified === true,
    widthMhz: chan(o.width_mhz),
    radios: objList(o.radios).map(parseRadio),
  };
}

/** Defensive parse of the route's answer (unknown values stay null). */
export function parseChannelPlan(raw: unknown): ChannelPlan {
  const o = obj(raw);
  return {
    conflicts: count(o?.conflicts),
    avoidable: count(o?.avoidable),
    unavoidable: count(o?.unavoidable),
    bands: objList(o?.bands).map(b => ({
      band: typeof b.band === 'string' ? b.band : '',
      conflicts: count(b.conflicts),
      minimum: count(b.minimum),
      unavoidable: count(b.unavoidable),
      avoidable: count(b.avoidable),
      exact: b.exact === true,
      minimumUnknown: b.minimum_unknown === 'search_budget' || b.minimum_unknown === 'no_search'
        ? b.minimum_unknown : null,
      left: count(b.left),
      resolved: objList(b.resolved).map(findingLine),
      added: objList(b.added).map(findingLine),
      verified: b.verified === true,
      suggestion: parseSuggestion(b.suggestion),
      widthVariant: parseSuggestion(b.width_variant),
    })),
    findings: objList(o?.findings).map(f => ({
      type: typeof f.type === 'string' ? f.type : '',
      band: typeof f.band === 'string' ? f.band : '',
      radios: objList(f.radios).map(radioLine),
      bandAtMinimum: typeof f.band_at_minimum === 'boolean' ? f.band_at_minimum : null,
      inSuggestion: f.in_suggestion === 'resolved' || f.in_suggestion === 'remains' ? f.in_suggestion : null,
      rfDowngraded: f.rf_downgraded === true,
    })),
    meshPairs: (Array.isArray(o?.mesh_pairs) ? o!.mesh_pairs as unknown[] : [])
      .map(p => objList(p).map(radioName))
      .filter(p => p.length === 2),
  };
}

export const FINDING_TEXT: Record<string, string> = {
  same_channel: 'Gleicher Kanal',
  overlap: 'Überlappende Kanalbreite',
  non_standard_24: '2,4 GHz außerhalb 1/6/11',
  dfs: 'DFS-Kanal (Information)',
};

export const PLAN_MIN_UNKNOWN = 'Minimum nicht berechnet';
const MIN_REASON: Record<'search_budget' | 'no_search', string> = {
  search_budget: 'Flotte zu groß für die Suche',
  no_search: 'für dieses Band gibt es noch keinen Vorschlag',
};

/** A band with conflicts but no proven minimum (search budget, 6 GHz). */
function unproven(b: PlanBand): boolean {
  return (b.conflicts ?? 0) > 0 && (b.minimumUnknown !== null || !b.exact);
}

/**
 * One line of the band summary, e.g. "7 Konflikte: 2 vermeidbar, 5
 * unvermeidbar …". Without a proven minimum (review of PR #161) it says so
 * and what the best suggestion found leaves, never "0 unvermeidbar".
 */
export function bandSummary(b: PlanBand): string {
  if (b.conflicts === null) return `${DASH} unbekannt`;
  if (b.conflicts === 0) return 'Keine Konflikte im Kanalplan (nur eigene Radios geprüft).';
  const n = b.conflicts === 1 ? '1 Konflikt' : `${fmtNum(b.conflicts)} Konflikte`;
  if (unproven(b)) {
    if (b.minimumUnknown === 'no_search' || !b.suggestion) {
      return `${n}: ${PLAN_MIN_UNKNOWN} – ${MIN_REASON.no_search}`;
    }
    return `${n}: ${PLAN_MIN_UNKNOWN} (${MIN_REASON.search_budget}); der beste gefundene Vorschlag lässt ${fmtNum(b.left)} übrig`;
  }
  // verified: every radio reported the channels it may use
  const list = b.suggestion?.verified ? 'den erlaubten Kanälen der Geräte' : 'der üblichen Kanalliste';
  return `${n}: ${fmtNum(b.avoidable)} vermeidbar, ${fmtNum(b.unavoidable)} unvermeidbar bei den heutigen Kanalbreiten und ${list}`;
}

export interface PlanKpis {
  avoidable: string;
  avoidableSub: string;
  unavoidable: string;
  unavoidableSub: string;
}

/**
 * The two KPI tiles. With a proven minimum in every band the numbers of the
 * issue; otherwise "—" with "Minimum nicht berechnet" and what the best
 * suggestion found leaves (review of PR #161).
 */
export function planKpis(plan: ChannelPlan): PlanKpis {
  if (!plan.bands.some(unproven)) {
    return {
      avoidable: fmtNum(plan.avoidable),
      avoidableSub: 'zählt in der Reparaturmeldung',
      unavoidable: fmtNum(plan.unavoidable),
      unavoidableSub: 'Information, bei heutigen Kanalbreiten',
    };
  }
  const lefts = plan.bands.filter(b => (b.conflicts ?? 0) > 0).map(b => b.left);
  const left = lefts.some(v => v === null) ? null : lefts.reduce<number>((a, v) => a + (v ?? 0), 0);
  return {
    avoidable: DASH,
    avoidableSub: `${PLAN_MIN_UNKNOWN}, offen`,
    unavoidable: DASH,
    unavoidableSub: `bester gefundener Vorschlag lässt ${fmtNum(left)} übrig`,
  };
}

/** "Kanal 36/160 → 100/160 MHz" or "Kanal 1/20 MHz (bleibt)". */
export function moveText(r: PlanRadio): string {
  const now = `${fmtNum(r.channelNow)}/${fmtNum(r.widthNow)}`;
  const next = `${fmtNum(r.channel)}/${fmtNum(r.width)}`;
  return r.changed ? `Kanal ${now} → ${next} MHz` : `Kanal ${now} MHz (bleibt)`;
}

/** The rows of a suggestion differ in whether the allowed channels are known. */
function allowedMixed(s: PlanSuggestion): boolean {
  return s.radios.some(r => r.allowedKnown) && s.radios.some(r => !r.allowedKnown);
}

/** Notes shown once under the head of a suggestion (1.59.13: not per row). */
export function suggestionNotes(s: PlanSuggestion): string[] {
  const unknown = !s.verified || (s.radios.length > 0 && s.radios.every(r => !r.allowedKnown));
  return unknown ? [PLAN_UNVERIFIED] : [];
}

/**
 * Notes of one suggested radio: DFS never safe; unverified only when the
 * rows differ (otherwise the head of the suggestion says it once).
 */
export function radioNotes(r: PlanRadio, s: PlanSuggestion): string[] {
  const out: string[] = [];
  if (r.dfs) out.push(PLAN_DFS);
  if (!r.allowedKnown && allowedMixed(s)) out.push(PLAN_UNVERIFIED);
  return out;
}

export const IN_SUGGESTION_TEXT: Record<'resolved' | 'remains', string> = {
  resolved: 'im Vorschlag gelöst',
  remains: 'bleibt im Vorschlag',
};

/** "Vorschlag: 5 Konflikte bleiben" with the exactness caveat. */
export function suggestionSummary(s: PlanSuggestion, label: string): string {
  const left = s.conflicts === null ? `${DASH} unbekannt`
    : s.conflicts === 1 ? '1 Konflikt bleibt' : `${fmtNum(s.conflicts)} Konflikte bleiben`;
  return `${label}: ${left}${s.exact ? '' : ` (${PLAN_NOT_EXACT})`}`;
}
