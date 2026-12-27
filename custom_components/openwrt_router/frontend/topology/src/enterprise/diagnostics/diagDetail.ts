/**
 * diagDetail.ts — GET details of one measurement point: parser and texts.
 *
 * The server decides how much it sends (`detail`): a brief, masked view for
 * readers, the measured facts for an administrator after the core's audited
 * read. Unknown codes get a neutral text here and are never echoed; what was
 * not measured is said, never left out.
 */

import type { Tone } from './diagnosticsTypes';
import { CAUSE_TEXT, CLASS_TEXT, STAGE_LABEL, STAGE_ORDER, formatMs, formatTs, outcomeView } from './diagnosticsLogic.ts';

export interface EvidenceItem {
  stage: string | null;
  family: string | null;
  kind: string | null;
  outcome: string | null;
  ok: boolean | null;
  targetId: string | null;
  fact: string | null;
  /** The stage does not apply to this router. */
  idle: boolean;
}

/** Something else that happened on the router around the time of the finding. */
export interface ContextLink {
  causeClass: string | null;
  hypothesis: string | null;
  /** Minutes before the finding; negative = after it. */
  minutesBefore: number | null;
}

export interface ContextSource {
  state: string | null;
  reason: string | null;
  /** null = the source cannot say (unknown), [] = nothing found. */
  links: ContextLink[] | null;
}

export interface DetailProbe {
  targetId: string;
  outcome: string | null;
  rttMs: number | null;
  ts: number | null;
}

export interface DetailView {
  /** brief / full / denied / core_unavailable */
  detail: string | null;
  hasFinding: boolean;
  changed: boolean;
  evidence: EvidenceItem[];
  also: Array<{ classification: string | null; stage: string | null; family: string | null }>;
  contradictions: Array<{ upstream: string | null; downstream: string | null; family: string | null }>;
  unmeasured: string[];
  downInterfaces: Array<{ name: string; vlan: boolean }>;
  config: ContextSource | null;
  security: ContextSource | null;
  probes: DetailProbe[];
}

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj | null => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Obj) : null);
const str = (v: unknown): string | null => (typeof v === 'string' && v !== '' ? v : null);
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const list = (v: unknown): Obj[] => (Array.isArray(v) ? v.map(obj).filter((x): x is Obj => x !== null) : []);

function parseEvidence(o: Obj): EvidenceItem {
  return {
    stage: str(o.stage), family: str(o.family), kind: str(o.kind), outcome: str(o.outcome),
    ok: typeof o.ok === 'boolean' ? o.ok : null, targetId: str(o.target_id), fact: str(o.fact), idle: false,
  };
}

function parseSource(v: unknown, key: string): ContextSource | null {
  const o = obj(v);
  if (!o) return null;
  return {
    state: str(o.state), reason: str(o.reason),
    links: Array.isArray(o[key])
      ? list(o[key]).map(l => ({ causeClass: str(l.cause_class), hypothesis: str(l.hypothesis), minutesBefore: num(l.minutes_before) }))
      : null,
  };
}

/** Every measured fact once, from the inside out (a stage repeats per address family). */
function chainEvidence(finding: Obj): EvidenceItem[] {
  const seen = new Set<string>();
  const items = [...list(obj(finding.chain)?.stages).flatMap(s => list(s.evidence)), ...list(finding.evidence)]
    .map(parseEvidence)
    .filter(e => {
      const key = [e.stage, e.family, e.kind, e.targetId, e.fact].join('|');
      return seen.has(key) ? false : Boolean(seen.add(key));
    });
  // "nein" is no fault where the stage does not apply (e.g. a router without IPv6).
  const idle = new Set(list(obj(finding.chain)?.stages).filter(s => s.state === 'not_applicable').map(s => `${str(s.stage)}|${str(s.family)}`));
  for (const e of items) e.idle = idle.has(`${e.stage}|${e.family}`);
  const rank = (s: string | null) => { const i = (STAGE_ORDER as readonly string[]).indexOf(s ?? ''); return i < 0 ? STAGE_ORDER.length : i; };
  return items.sort((a, b) => rank(a.stage) - rank(b.stage));
}

export function parseDetail(raw: unknown): DetailView {
  const o = obj(raw) ?? {};
  const f = obj(o.finding);
  const context = obj(o.context);
  return {
    detail: str(o.detail),
    hasFinding: f !== null,
    changed: Boolean(f && obj(f.change)),
    evidence: f ? chainEvidence(f) : [],
    also: list(f?.also).map(a => ({ classification: str(a.classification), stage: str(a.stage), family: str(a.family) })),
    contradictions: list(f?.contradictions).map(c => ({ upstream: str(c.upstream), downstream: str(c.downstream), family: str(c.family) })),
    unmeasured: Array.isArray(f?.unmeasured) ? f.unmeasured.filter((x): x is string => typeof x === 'string') : [],
    downInterfaces: list(o.down_interfaces).flatMap(d => {
      const name = str(d.interface) ?? str(d.name);
      return name ? [{ name, vlan: d.vlan === true }] : [];
    }),
    config: parseSource(context?.configuration, 'changes'),
    security: parseSource(context?.security, 'incidents'),
    probes: list(o.probes).flatMap(p => {
      const targetId = str(p.target_id);
      return targetId ? [{ targetId, outcome: str(p.outcome), rttMs: num(p.rtt_ms), ts: num(p.ts) }] : [];
    }),
  };
}

// ── Texts ────────────────────────────────────────────────────────────────

const FACT_TEXT: Record<string, string> = {
  management_reachable: 'Router antwortet Home Assistant',
  interface_up: 'Schnittstellen im Heimnetz aktiv',
  wan_up: 'WAN verbunden',
  default_route: 'Standardroute vorhanden',
};

const HYPOTHESIS_TEXT: Record<string, string> = {
  config_change_area_unknown: 'Einstellung geändert',
  config_change_vlan: 'VLAN geändert',
  config_change_interface: 'Schnittstelle geändert',
  config_change_mgmt_ip: 'Adresse des Routers geändert',
  config_change_dhcp: 'DHCP geändert',
  config_change_routing: 'Routen geändert',
  config_change_dns: 'DNS geändert',
  config_change_firewall: 'Firewall geändert',
  possible_firewall_restriction: 'Firewall geändert',
  security_incident_nearby: 'Sicherheitsvorfall am selben Router',
};

const SOURCE_REASON_TEXT: Record<string, string> = {
  drift_check_off: 'Die Prüfung auf geänderte Einstellungen ist aus.',
  security_center_off: 'Das Security Center ist aus.',
  security_center_not_running: 'Das Security Center läuft nicht.',
  core_unavailable: 'Der Enterprise Core läuft nicht.',
  listening_since_after_window_start: 'Home Assistant beobachtet erst seit kurzem. Frühere Änderungen können fehlen.',
  config_notes_dropped: 'Es gab sehr viele Änderungen. Einzelne können fehlen.',
};

function familyText(family: string | null): string {
  return family === 'ipv4' ? ' (IPv4)' : family === 'ipv6' ? ' (IPv6)' : '';
}

export function stageText(stage: string | null, family: string | null): string {
  return `${(stage && STAGE_LABEL[stage]) || 'unbekannt'}${familyText(family)}`;
}

export interface EvidenceView { place: string; text: string; result: string; tone: Tone }

export function evidenceView(e: EvidenceItem): EvidenceView {
  const place = stageText(e.stage, e.family);
  if (e.kind === 'fact') {
    return {
      place,
      text: (e.fact && FACT_TEXT[e.fact]) || 'Angabe des Routers',
      result: e.ok === null ? 'unklar' : e.ok ? 'ja' : 'nein',
      tone: e.ok === null || (e.idle && !e.ok) ? 'muted' : e.ok ? 'ok' : 'critical',
    };
  }
  const kind = e.kind === 'icmp' ? 'Ping' : e.kind ? e.kind.toUpperCase() : 'Messung';
  const o = outcomeView(e.outcome);
  return { place, text: e.targetId && e.targetId !== 'next_hop' ? `${kind} zu ${e.targetId}` : e.targetId ? `${kind} zur nächsten Station` : kind, result: o.text, tone: e.idle && o.tone !== 'ok' ? 'muted' : o.tone };
}

/** `ipv4:gateway` entries as one sentence part per address family. */
export function unmeasuredTexts(items: readonly string[]): string[] {
  const families = new Map<string, string[]>();
  for (const item of items) {
    const [family, stage] = item.split(':');
    if (!stage || !STAGE_LABEL[stage]) continue;
    families.set(family, [...(families.get(family) ?? []), STAGE_LABEL[stage]]);
  }
  return [...families].map(([family, stages]) => `${family.replace('ipv', 'IPv')}: ${stages.join(', ')}`);
}

export function problemText(classification: string | null): string {
  return (classification && CLASS_TEXT[classification]) || 'Weiteres Problem';
}

export function linkText(l: ContextLink): string {
  const what = (l.hypothesis && HYPOTHESIS_TEXT[l.hypothesis]) || 'Ereignis';
  const n = l.minutesBefore;
  const when = n === null ? '' : n === 0 ? ', zur selben Zeit' : `, ${Math.abs(n)} Min. ${n > 0 ? 'davor' : 'danach'}`;
  const cause = l.causeClass && l.causeClass !== 'unknown' ? CAUSE_TEXT[l.causeClass] : undefined;
  return `${what}${when}${cause ? ` (als Ursache ${cause})` : ''}`;
}

/** What a source without a finding says; never "nothing" when it cannot know. */
export function sourceNote(s: ContextSource, nothing: string): string | null {
  const why = s.reason ? SOURCE_REASON_TEXT[s.reason] ?? null : null;
  if (s.links === null) return why ?? 'Nicht bekannt.';
  if (s.state === 'partial') return why ?? 'Die Angaben sind unvollständig.';
  return s.links.length === 0 ? nothing : null;
}

export function detailNote(detail: string | null): string | null {
  if (detail === 'full') return null;
  if (detail === 'brief') return 'Die einzelnen Messungen sehen nur Administratoren.';
  if (detail === 'denied') return 'Home Assistant hat das Lesen der einzelnen Messungen abgelehnt.';
  return 'Die einzelnen Messungen sind im Moment nicht verfügbar.';
}

export function probeText(p: DetailProbe): string {
  const answered = p.outcome === 'ok' || p.outcome === 'nxdomain';
  return [answered && p.rttMs !== null ? formatMs(p.rttMs) : null, p.ts !== null ? formatTs(p.ts) : null].filter(Boolean).join(' · ');
}
