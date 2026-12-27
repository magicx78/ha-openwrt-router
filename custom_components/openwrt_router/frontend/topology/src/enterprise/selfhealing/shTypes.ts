/**
 * shTypes.ts — the "Self-Healing" tab's view of the five GET routes of
 * heal_views.py (/api/openwrt_router/enterprise/selfhealing/v1/…). Every
 * value the server may leave out or send in an unexpected form is `null`
 * here ("unknown"), never a guessed default; codes stay raw strings (the
 * texts come from shTexts.ts).
 *
 * Where the difference matters (`Opt<T>`), a key missing from the answer is
 * `undefined` (shown as "unbekannt") and only an explicit null of the server
 * is `null` (shown as "keine"). An answer of the wrong shape is never parsed
 * into empty values: the parser throws ShApiError(status, 'invalid_body').
 */

/** undefined: the key is missing (unknown); null: the server said "none"; else the value. */
export type Opt<T> = T | null | undefined;

export interface ShHass {
  callApi<T>(method: 'GET', path: string): Promise<T>;
  auth?: {
    data?: { access_token?: string };
    expired?: boolean;
    refreshAccessToken?: () => Promise<unknown>;
  };
  user?: { is_admin?: boolean };
  /** Home Assistant's UI language (the notice of a refused step follows it, 1.59.10). */
  language?: string;
  locale?: { language?: string };
}

/** A hold of a router or of the fleet (no wall times: seconds left on the safety clock). */
export interface Hold {
  reason: string | null;
  fleet: boolean | null;
  /** Only an administrator ends it. */
  noEnd: boolean | null;
  remainingS: number | null;
  actionId: string | null;
}

export interface RouterRow {
  routerId: string;
  /** The router's name (device or entry title, never an address; admins only); null: none sent. */
  name: string | null;
  loaded: boolean | null;
  configuredMode: string | null;
  effectiveMode: string | null;
  held: boolean | null;
  hold: Hold | null;
  open: number | null;
  /** false: repairs are not released for this router (others are on trial). */
  released: boolean | null;
}

export interface Counts {
  total: number | null;
  open: number | null;
  /** Every state the server listed; a missing state is unknown, not 0. */
  byState: Readonly<Record<string, number>>;
  /** Entries of by_state that could not be read (no code, or not a whole number >= 0); never dropped silently. */
  byStateUnreadable: number;
  routers: number | null;
  routersHeld: number | null;
}

export interface Overview {
  /** 'on', 'module_disabled', or what else the server says (raw). */
  status: string | null;
  generatedAt: number | null;
  releaseMode: string | null;
  /** A repair can be approved in this build right now (write path built in AND delivery latch open). */
  writePath: boolean | null;
  /** The delivery latch alone (C2-G); anything but true counts as shut. */
  writePathReleased: boolean | null;
  /** Who reads: an administrator, and with a login session (the only token the writing routes accept). */
  viewer: { admin: boolean | null; session: boolean | null } | null;
  /** Breakers, holds and the fleet pause (admins only; null: not in the answer). */
  escalation: Escalation | null;
  automaticRollback: string | null;
  fleet: {
    paused: boolean | null;
    held: boolean | null;
    pauseReason: string | null;
    pauseRemainingS: number | null;
    hold: Hold | null;
  };
  counts: Counts;
  lastActivity: number | null;
  /** null: the server sent no router list (the masked brief for non-admins). */
  routers: RouterRow[] | null;
  /** Router rows of the answer without a valid id or form (not shown, but counted). */
  routersUnreadable: number;
  pendingIncidents: number | null;
}

/** One thing that waits for a person or for time (heal_escalation.EscalationItem). */
export interface EscalationItem {
  kind: string | null;
  cause: string | null;
  routerId: string | null;
  actionId: string | null;
  actionType: string | null;
  /** The breaker key's component (``kind:name``); null: none. */
  component: string | null;
  sinceSAgo: number | null;
  remainingS: number | null;
}

/** One breaker key (router, action, component) of heal_escalation. */
export interface BreakerKey {
  routerId: string | null;
  actionType: string | null;
  phase: string | null;
  failures: number | null;
  cause: string | null;
  cooldownRemainingS: number | null;
}

/** heal_escalation.EscalationView as the overview sends it to administrators. */
export interface Escalation {
  breakersOpen: number | null;
  breakersHalfOpen: number | null;
  fleet: {
    paused: boolean | null;
    cause: string | null;
    remainingS: number | null;
    endUnknown: boolean | null;
    failures24h: number | null;
    threshold: number | null;
  };
  keys: BreakerKey[];
  items: EscalationItem[];
  itemsDropped: number | null;
}

export interface Flags {
  interrupted: boolean | null;
  inMaintenance: boolean | null;
  acknowledgedByAdmin: boolean | null;
  holdReleased: boolean | null;
}

/** One row of GET …/actions. */
export interface ActionRow {
  actionId: string;
  routerId: string | null;
  state: string | null;
  terminal: boolean | null;
  createdAt: number | null;
  updatedAt: number | null;
  actionType: string | null;
  incidentId: string | null;
  incidentType: string | null;
  incidentReopen: number | null;
  /** undefined: not in the answer (unknown); null: the server says there is no cause. */
  causeCode: Opt<string>;
  causeLevel: string | null;
  decision: string | null;
  riskClass: number | null;
  flags: Flags;
}

export interface ActionList {
  generatedAt: number | null;
  total: number | null;
  limit: number | null;
  offset: number | null;
  /** The readable rows (a row without a valid id or form is dropped and counted in `unreadable`). */
  actions: ActionRow[];
  /** How many rows the answer had (readable or not). */
  received: number;
  /** Rows of the answer that could not be read. */
  unreadable: number;
}

export interface HistoryEntry {
  fromState: string | null;
  toState: string | null;
  ts: number | null;
  actor: string | null;
  reason: string | null;
}

export interface Factor {
  factor: string | null;
  value: number | null;
  reason: string | null;
}

export interface Decision {
  outcome: string | null;
  score: number | null;
  factors: Factor[];
  why: string | null;
  whyNot: string | null;
}

export interface Risk {
  riskClass: number | null;
  reasons: string[];
}

export interface Cause {
  /** undefined: not in the answer (unknown); null: no cause code. */
  code: Opt<string>;
  status: string | null;
  level: string | null;
  confidence: number | null;
  sourceFamilies: string[];
}

export interface Check {
  check: string | null;
  outcome: string | null;
  reason: string | null;
}

export interface Change {
  kind: string | null;
  target: string | null;
  effect: string | null;
}

export type Impact = Readonly<Record<string, number | string | null>>;

/** GET …/actions/{id}: the record (a part the server did not send is null). */
export interface RecordDetail extends ActionRow {
  /** undefined: not in the answer (unknown); null: the server says there is no cause. */
  cause: Opt<Cause>;
  decisionDetail: Decision | null;
  risk: Risk | null;
  history: HistoryEntry[];
  preflight: Check[] | null;
  approvalStatus: string | null;
  /** The approval ticket's binding (sent back with an approval; never shown). */
  approvalBindingHash: string | null;
  approvalExpiresAt: number | null;
  /** The preflight's fingerprint (sent back with an approval; never shown). */
  stateFingerprint: string | null;
  /** Parameters of the action (codes only, e.g. the service of a restart). */
  params: Readonly<Record<string, string>>;
  backupVersionId: Opt<string>;
  backupReason: Opt<string>;
  expectedImpact: Impact | null;
  verificationResult: Opt<string>;
  verificationChecks: Check[] | null;
  /** `verify.started_at` on the server's safety clock (it can lag behind the wall clock); null: not set yet. */
  verifyStartedAt: number | null;
  /** `verify.before`: a measurement from before the call is stored; null: not readable. */
  verifyHasBefore: boolean | null;
  rollbackMechanism: string | null;
  rollbackStatement: string | null;
  rollbackStatus: string | null;
  executionAttempt: number | null;
  callResult: string | null;
  /** undefined: not in the answer; []: none (the router itself). */
  components: { kind: string | null; name: string | null }[] | undefined;
  /** undefined: not in the answer; [] (or null from the server): none. */
  plannedChanges: Change[] | undefined;
  prerequisites: string[];
  playbookId: Opt<string>;
  playbookVersion: number | null;
}

/** Why a router is confirmed: no current data for a DNS restart (docs 18.10), or it might hang behind the target (docs 18.12). */
export type NeighbourReason = 'dns' | 'placement';

/** A router the admin confirms one by one before an approval: one list for both reasons. */
export interface Neighbour {
  /** "n" and 16 hex digits (never an entry id, an address or a name). */
  token: string;
  /** A name to show; null: none. */
  name: string | null;
  /** Why it is confirmed (sorted, at least one). */
  reasons: NeighbourReason[];
}

export interface Detail {
  generatedAt: number | null;
  action: RecordDetail;
  routerHold: Opt<Hold>;
  effectiveMode: string | null;
  /** The routers to confirm for an approval ([]: none); null: not readable (or missing, or broken), the approval is refused. */
  neighboursToConfirm: Neighbour[] | null;
}

export interface Gate {
  permission: string | null;
  effectiveMode: string | null;
  reasons: string[];
  allowlisted: boolean | null;
  inRelease: boolean | null;
  executableNow: boolean | null;
}

export interface Contribution {
  factor: string | null;
  points: number | null;
  reason: string | null;
}

export interface Rule {
  code: string | null;
  outcome: string | null;
  blocking: boolean | null;
}

export interface Policy {
  actionType: string | null;
  outcome: string | null;
  why: string | null;
  whyNot: string | null;
  refusal: string | null;
  writes: boolean | null;
  impact: Impact | null;
  scoreTotal: number | null;
  contributions: Contribution[];
  riskClass: number | null;
  riskReasons: string[];
  riskMissing: string[];
  riskAssessed: boolean | null;
  rules: Rule[];
  /** The recovery statement rule (`recovery_statement`): rollback kind and statement code. */
  recovery: { rollback: string | null; statement: string | null } | null;
}

export interface Facts {
  known: string[];
  unknown: string[];
}

/** A facts source's candidate: decided, explained, NEVER executed (label "candidate"). */
export interface Candidate {
  actionType: string | null;
  playbookId: Opt<string>;
  playbookVersion: number | null;
  outcome: string | null;
  /** `candidate_failed`: the evaluation of the candidate failed. */
  error: string | null;
  policy: Policy | null;
  gate: Gate | null;
  facts: Facts | null;
  plannedChanges: Change[] | undefined;
}

export interface Explanation {
  policy: Policy | null;
  gate: Gate | null;
  facts: Facts | null;
  candidate: Candidate | null;
}

/** One check of a plan's preflight (heal_preflight.CheckResult). */
export interface PlanCheck {
  check: string | null;
  /** pass, fail, unknown, not_applicable (or what else the server says). */
  status: string | null;
  critical: boolean | null;
  blocks: boolean | null;
  reason: string | null;
}

/** The plan's preflight block (heal_engine.Plan.preflight). */
export interface PlanPreflight {
  verdict: string | null;
  reason: string | null;
  actionType: string | null;
  blocking: string[];
  checks: PlanCheck[];
}

/** One entry of GET …/plans (what would be proposed and what would block). */
export interface Plan {
  actionId: string | null;
  state: string | null;
  executable: boolean | null;
  /** undefined: not in the answer (unknown); [] only for an explicit null or an empty list. */
  blockers: string[] | undefined;
  /** Blocker entries that are not a code (not shown, but counted). */
  blockersUnreadable: number;
  /** C2-H: the blockers that stop an execution anyway (breaker, hold, fleet pause …); undefined: not in the answer. */
  blockedBy: string[] | undefined;
  /** `blocked_by` entries that are not a code (not shown, but counted). */
  blockedByUnreadable: number;
  decision: Decision | null;
  risk: Risk | null;
  proposedActionType: string | null;
  plannedChanges: Change[] | undefined;
  explanation: Explanation | null;
  /** undefined: not in the answer (unknown); null: the server sent none. */
  preflight: Opt<PlanPreflight>;
}

export interface RouterSetting {
  mode: string | null;
  allowlist: { actionType: string | null; maxRisk: number | null }[];
}

export interface Settings {
  generatedAt: number | null;
  moduleSwitch: boolean | null;
  enabled: boolean | null;
  limits: Readonly<Record<string, number>>;
  retentionS: number | null;
  maxActions: number | null;
  routers: Readonly<Record<string, RouterSetting>>;
}

/**
 * The tab's only network access: GET requests to the read routes of
 * heal_views.py. `signal` cancels a request (the loader aborts a load on
 * unmount and before the next one); every request also ends after 30 s.
 */
export interface ShApi {
  overview(signal?: AbortSignal): Promise<Overview>;
  actions(signal?: AbortSignal): Promise<ActionList>;
  action(actionId: string, signal?: AbortSignal): Promise<Detail>;
  /** The plan of one record (null: the server listed none for it). */
  plan(actionId: string, signal?: AbortSignal): Promise<Plan | null>;
  settings(signal?: AbortSignal): Promise<Settings>;
}

/** The answer of a writing route (heal_views, C2-E). */
export interface WriteResult {
  ok: boolean;
  /** The flow's code (approved, preflight_started, mode_observe …). */
  code: string;
  /** The record the step is about, when the server names one. */
  actionId: string | null;
}

/** What an approval sends back: the ticket and the preflight it was made for, and the confirmation. */
export interface ApproveInput {
  bindingHash: string;
  fingerprint: string;
  /** "The stored configuration is the running one": must be literally true, else nothing is sent. */
  savedConfigIsRunning: boolean;
  /** The tokens of the ticked router boxes (docs 18.10); missing or empty: none. Invalid tokens: nothing is sent. */
  neighboursConfirmed?: readonly string[];
}

/**
 * The tab's ONLY writing access (shWriteApi.ts): POST requests to the
 * writing routes of heal_views.py. Errors are ShApiError(status, code,
 * {field, reason}).
 */
export interface ShWriteApi {
  setMode(routerId: string, mode: 'observe' | 'approval'): Promise<WriteResult>;
  preflight(actionId: string): Promise<WriteResult>;
  approve(actionId: string, input: ApproveInput): Promise<WriteResult>;
  reject(actionId: string): Promise<WriteResult>;
  /** C2-H: end a record before its call (proposed … approved). */
  cancel(actionId: string): Promise<WriteResult>;
  /** C2-H: hand a record to manual handling (proposed, waiting_approval, failed). */
  escalate(actionId: string): Promise<WriteResult>;
  /** C2-H: end a record that hangs in executing/verifying/rolling_back (ends as manual recovery). */
  releaseStuck(actionId: string): Promise<WriteResult>;
  /** C2-H: release the hold of a router (routerId) or of the fleet (null). */
  releaseHold(routerId: string | null): Promise<WriteResult>;
  /** C2-H: acknowledge an open breaker (router, action, component). */
  acknowledgeBreaker(routerId: string, actionType: string, component: string): Promise<WriteResult>;
}
