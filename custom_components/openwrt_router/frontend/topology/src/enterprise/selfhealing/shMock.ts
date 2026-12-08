/**
 * shMock.ts — DEV ONLY: the Self-Healing tab on recorded route answers
 * (shFixture.json, made by the real heal_views.py routes and checked by
 * tests/test_sh_panel_fixture_v1530.py; ids are invented, no address or name). main.tsx imports
 * this behind import.meta.env.DEV for ?selfhealingmock[=scenario], so the
 * production build drops it and the fixture.
 *
 * Scenarios: default (records, one open), empty (nothing observed yet),
 * held (router hold and fleet pause), candidate (a plan with a candidate),
 * user (a non-administrator: counts only), forbidden (panel not open to all),
 * off (module switched off), notrunning (503), error (the requests fail),
 * invalid (the overview answers 200 without JSON), partial (the list has an
 * unreadable row and a total that does not match), stale (the answers of the
 * first half second arrive, every later request fails: press "Aktualisieren").
 *
 * released (C2-G): the delivery latch OPEN, from shFixtureReleased.json
 * (tests/test_sh_panel_fixture_released_c2g.py): a repair waiting for
 * approval, one that ended in MANUAL_RECOVERY_REQUIRED, an open breaker,
 * router holds and a fleet pause; the controls are shown. The writing mock
 * answers like the recorded routes (approval with the ticket: 200; mode:
 * 200; reject: 200) after 600 ms and changes nothing in the fixture.
 * released-user: the same with a non-administrator (no controls).
 * C2-H: released also shows a fleet hold (no end), so every admin step has
 * a button (breaker, router hold, fleet hold, cancel, escalate); the waiting
 * approval is then blocked anyway (no "Freigeben …", the reasons instead).
 * released-clear: the same answers without holds, pause and breaker, so the
 * approval can be given (dialog up to just before sending).
 * released-preflight (1.59.10): released-clear plus the proposal before its
 * preflight (detail_proposed, shown as proposed in the list). The first
 * "Vorabprüfung starten" gets the recorded refusal right after a restart
 * (409 netdiag_not_measured), the second one the recorded 202: the waiting
 * repair opens with "Freigeben …". ?shlang=en gives Home Assistant's language
 * as English (the notice of a refused step follows it).
 */

import fixture from './shFixture.json';
import releasedFixture from './shFixtureReleased.json';
import { ShApiError, invalidBody, parseActions, parseDetail, parseOverview, parsePlans, parseSettings } from './shLogic.ts';
import type { ShApi, ShHass, ShWriteApi, WriteResult } from './shTypes';

type Answer = { status: number; body: unknown };
const F = fixture as unknown as Record<string, Answer>;
const FR = releasedFixture as unknown as Record<string, Answer>;

export function mockHass(scenario: string, language: string | null = null): ShHass {
  const admin = scenario !== 'user' && scenario !== 'forbidden' && scenario !== 'released-user';
  return {
    callApi: () => Promise.reject(new Error('mock')),
    user: { is_admin: admin },
    ...(language ? { language, locale: { language } } : {}),
  };
}

/** A 200 whose body is no JSON (an HTML error page of a proxy, say). */
const NOT_JSON: Answer = { status: 200, body: Symbol('not-json') };

/** The partial list: the recorded rows, one unreadable row, and a total that does not match. */
function partialList(): Answer {
  const b = structuredClone(F.actions.body) as { actions: unknown[]; total: number };
  b.actions.push({ action_id: 'kaputt', state: 'proposed' });
  b.total = 4;
  return { status: 200, body: b };
}

function answer<T>(key: string | Answer, parse: (b: unknown) => T): Promise<T> {
  const a = typeof key === 'string' ? F[key] : key;
  const delay = 150;
  return new Promise((resolve, reject) => {
    setTimeout(() => {
      if (!a) return reject(new Error(`no fixture ${String(key)}`));
      if (a.status !== 200) {
        const b = (a.body ?? {}) as { code?: string };
        return reject(new ShApiError(a.status, typeof b.code === 'string' ? b.code : ''));
      }
      if (typeof a.body === 'symbol') return reject(invalidBody('json', a.status));
      try {
        resolve(parse(a.body));
      } catch (err) {
        // the real client keeps the answer's status on a wrong shape
        reject(err instanceof ShApiError && err.code === 'invalid_body' ? invalidBody(err.details.field ?? 'body', a.status) : err);
      }
    }, delay);
  });
}

/**
 * stale: the routes answer during the first half second (React's dev mode
 * mounts the tab twice at once), every later request fails.
 */
function answersThenFail(api: ShApi, windowMs = 500): ShApi {
  let t0: number | null = null;
  const gate = <T>(run: () => Promise<T>): Promise<T> => {
    const now = Date.now();
    if (t0 === null) t0 = now;
    return now - t0 <= windowMs ? run() : Promise.reject(new Error('mock: request failed'));
  };
  return {
    overview: () => gate(() => api.overview()),
    actions: () => gate(() => api.actions()),
    action: (id: string) => gate(() => api.action(id)),
    plan: (id: string) => gate(() => api.plan(id)),
    settings: () => gate(() => api.settings()),
  };
}

/** Time fields of the recorded answers (seconds since the epoch). */
const TIME_KEY = /(_at|^ts|^since|^until|^paused_until|^last_activity)$/;
/** How long the mock's waiting approval stays valid. */
export const MOCK_APPROVAL_VALID_S = 600;

/**
 * The released answers moved to NOW (dev mock only; shFixtureReleased.json
 * stays the recorded route answer): every time field moves by the same
 * offset so the newest one lies a minute ago, generated_at is now and the
 * waiting approval stays valid for another ten minutes from this call.
 */
export function shiftReleased(a: Answer, nowS: number = Date.now() / 1000): Answer {
  let newest = 0;
  const scan = (v: unknown, k: string | null): void => {
    if (Array.isArray(v)) v.forEach(x => scan(x, k));
    else if (v && typeof v === 'object') Object.entries(v).forEach(([kk, vv]) => scan(vv, kk));
    else if (k && k !== 'expires_at' && TIME_KEY.test(k) && typeof v === 'number' && v > 1e9) newest = Math.max(newest, v);
  };
  Object.values(FR).forEach(x => scan(x.body, null));
  const offset = newest > 0 ? nowS - 60 - newest : 0;
  const move = (v: unknown, k: string | null): unknown => {
    if (Array.isArray(v)) return v.map(x => move(x, k));
    if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([kk, vv]) => [kk, move(vv, kk)]));
    if (k === 'expires_at' && typeof v === 'number') return nowS + MOCK_APPROVAL_VALID_S;
    if (k === 'generated_at' && typeof v === 'number') return nowS;
    if (k && TIME_KEY.test(k) && typeof v === 'number' && v > 1e9) return v + offset;
    return v;
  };
  return { status: a.status, body: move(a.body, null) };
}

const fresh = (key: string): Answer => shiftReleased(FR[key]);

type Obj = Record<string, unknown>;
/** C2-H: the released overview with a fleet hold (released) or with nothing that blocks (released-clear). */
export function releasedOverview(a: Answer, how: 'fleet_hold' | 'clear'): Answer {
  const b = structuredClone(a.body) as Obj;
  const fleet = (b.fleet ?? {}) as Obj;
  const esc = b.escalation as Obj | undefined;
  if (how === 'fleet_hold') {
    b.fleet = { ...fleet, held: true, hold: { action_id: null, fleet: true, no_end: true, reason: 'store_damaged', remaining_s: null } };
    return { status: a.status, body: b };
  }
  b.fleet = { ...fleet, held: false, hold: null, paused: false, pause_reason: null, pause_remaining_s: null };
  b.routers = ((b.routers ?? []) as Obj[]).map(r => ({ ...r, held: false, hold: null, effective_mode: r.configured_mode }));
  if (esc) {
    b.escalation = {
      ...esc,
      counts: { ...(esc.counts as Obj), breakers_open: 0, admin_only: 0, items: 0 },
      fleet: { ...(esc.fleet as Obj), paused: false, cause: null, remaining_s: null },
      items: [], keys: [], routers: {},
    };
  }
  return { status: a.status, body: b };
}

/** The id of the recorded proposal before its preflight (released-preflight). */
const proposedId = (): string | null =>
  (FR.detail_proposed?.body as { action?: { action_id?: string } } | undefined)?.action?.action_id ?? null;

/** The list with the recorded proposal still proposed (its preflight has not run in this scenario). */
function withProposal(a: Answer): Answer {
  const b = structuredClone(a.body) as { actions: Obj[] };
  const id = proposedId();
  b.actions = b.actions.map(r => (r.action_id === id ? { ...r, state: 'proposed', terminal: false } : r));
  return { status: a.status, body: b };
}

function releasedApi(user: boolean, clear = false, proposal = false): ShApi {
  const byId = (id: string) => [...(proposal ? ['detail_proposed'] : []), 'detail_waiting', 'detail_manual'].find(
    k => (FR[k]?.body as { action?: { action_id?: string } } | undefined)?.action?.action_id === id,
  );
  return {
    overview: () => answer(user ? fresh('user_overview') : releasedOverview(fresh('overview'), clear ? 'clear' : 'fleet_hold'), parseOverview),
    actions: () => answer(proposal ? withProposal(fresh('actions')) : fresh('actions'), parseActions),
    action: (id: string) => {
      const key = byId(id);
      return key ? answer(fresh(key), parseDetail) : answer(F.unknown_action, parseDetail);
    },
    plan: (id: string) => (proposal && id === proposedId()
      ? answer(fresh('plan_proposed'), parsePlans).then(all => all[0] ?? null)
      : answer(fresh('plans'), parsePlans).then(all => all.find(p => p.actionId === id) ?? null)),
    settings: () => answer(fresh('settings'), parseSettings),
  };
}

/** A recorded error answer of a writing route, as the real client turns it into an error. */
function recordedFailure(key: string): Promise<WriteResult> {
  const a = FR[key];
  const b = (a?.body ?? {}) as { code?: string; details?: { reason?: string } };
  return new Promise((_, reject) => setTimeout(
    () => reject(new ShApiError(a?.status ?? null, b.code ?? '', { reason: b.details?.reason })), 600,
  ));
}

/** The writing mock: answers like the recorded routes, changes nothing. */
export function createMockShWriteApi(scenario: string): ShWriteApi {
  const ok = (code: string, actionId: string | null = null): Promise<WriteResult> =>
    new Promise(resolve => setTimeout(() => resolve({ ok: true, code, actionId }), 600));
  const fail = (status: number, code: string, reason?: string): Promise<WriteResult> =>
    new Promise((_, reject) => setTimeout(() => reject(new ShApiError(status, code, { reason })), 600));
  if (scenario === 'error') {
    const down = () => Promise.reject(new Error('mock: request failed'));
    return {
      setMode: down, preflight: down, approve: down, reject: down,
      cancel: down, escalate: down, releaseStuck: down, releaseHold: down, acknowledgeBreaker: down,
    };
  }
  // released-preflight: the first preflight is refused like right after a restart, the next one starts
  let refusals = scenario === 'released-preflight' ? 1 : 0;
  const waitingId = (FR.detail_waiting?.body as { action?: { action_id?: string } } | undefined)?.action?.action_id ?? null;
  return {
    setMode: (_rid, mode) => ok(`mode_${mode}`),
    preflight: id => {
      if (refusals > 0) {
        refusals -= 1;
        return recordedFailure('preflight_refused_netdiag');
      }
      return scenario === 'released-preflight' ? ok('preflight_started', waitingId) : ok('preflight_started', id);
    },
    approve: (id, input) => (input.savedConfigIsRunning === true ? ok('approved', id) : fail(400, 'invalid_request', 'missing')),
    // the recorded refusal of a stale ticket, for an id the fixture does not know
    reject: id => (FR.detail_waiting && (FR.detail_waiting.body as { action: { action_id: string } }).action.action_id === id
      ? ok('rejected_by_admin', id) : fail(409, 'refused', 'not_waiting_approval')),
    cancel: id => ok('cancelled_by_admin', id),
    escalate: id => ok('escalated_by_admin', id),
    // the recorded answer while the step still runs in the engine
    releaseStuck: () => fail(409, 'refused', 'action_busy'),
    releaseHold: routerId => ok(routerId === null ? 'fleet_hold_released' : 'hold_released'),
    acknowledgeBreaker: () => ok('breaker_acknowledged'),
  };
}

export function createMockShApi(scenario: string): ShApi {
  if (scenario === 'released' || scenario === 'released-user' || scenario === 'released-clear' || scenario === 'released-preflight') {
    return releasedApi(scenario === 'released-user', scenario === 'released-clear' || scenario === 'released-preflight', scenario === 'released-preflight');
  }
  const fail = () => Promise.reject(new Error('mock: request failed'));
  if (scenario === 'error') {
    return { overview: fail, actions: fail, action: fail, plan: fail, settings: fail };
  }
  const ov = {
    empty: 'empty_overview', held: 'held_overview', user: 'user_overview', forbidden: 'user_overview_closed_panel',
    off: 'disabled_overview', notrunning: 'not_running',
  }[scenario] ?? 'overview';
  const list = scenario === 'empty' ? 'empty_actions' : scenario === 'partial' ? partialList() : 'actions';
  if (scenario === 'stale') return answersThenFail(createMockShApi('default'));
  return {
    overview: () => answer(scenario === 'invalid' ? NOT_JSON : ov, parseOverview),
    actions: () => answer(list, parseActions),
    action: (id: string) => {
      const keys = scenario === 'held' ? ['held_detail', 'detail_open', 'detail_closed'] : ['detail_open', 'detail_closed', 'held_detail'];
      const key = keys.find(k => (F[k]?.body as { action?: { action_id?: string } } | undefined)?.action?.action_id === id);
      return key ? answer(key, parseDetail) : answer('unknown_action', parseDetail);
    },
    plan: (id: string) => {
      const keys = scenario === 'candidate' ? ['plan_candidate', 'plan_open', 'plan_closed']
        : scenario === 'held' ? ['held_plan', 'plan_open', 'plan_closed'] : ['plan_open', 'plan_closed'];
      return Promise.all(keys.map(k => answer(k, parsePlans).catch(() => [])))
        .then(all => all.flat().find(p => p.actionId === id) ?? null);
    },
    settings: () => answer('settings', parseSettings),
  };
}
