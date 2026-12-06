/**
 * shWriteApi.ts — the ONLY file of the Self-Healing tab that changes
 * something: POST requests to the writing routes of heal_views.py (C2-E,
 * C2-H) under /api/openwrt_router/enterprise/selfhealing/v1:
 *
 *   settings                     {router_id, mode: observe|approval}
 *   actions/{id}/preflight       {}
 *   actions/{id}/approve         {binding_hash, preflight_fingerprint, acknowledged: ["saved_config_is_running"]
 *                                 [, neighbours_confirmed: [token, …]]}   (only when routers were ticked, docs 18.10)
 *   actions/{id}/reject          {}
 *   actions/{id}/cancel          {}
 *   actions/{id}/escalate        {}
 *   actions/{id}/release-stuck   {}
 *   holds/release                {router_id} | {fleet: true}
 *   breakers/acknowledge         {router_id, action_type, component}
 *
 * The server decides (latch, admin, login session, ticket, preflight); this
 * client only refuses to send what can never be right: an id that is not a
 * record or router id, a hash that is not 64 hex, an approval without the
 * confirmation literally true. Then nothing leaves the browser
 * (shWrite.test.mjs). Bearer fetch on the same origin like shApi.ts; a 401
 * is retried once after a token refresh (the server did nothing on a 401).
 * Without a token nothing is sent (ShApiError(null, 'not_connected')).
 *
 * The tab never calls this directly: shFlow.ts does, and only after a
 * confirmed dialog (and, for an approval, the ticked confirmation).
 */

import { ACTION_ID_RE, BREAKER_PART_RE, HASH_RE, NEIGHBOURS_MAX, NEIGHBOUR_TOKEN_RE, REQUEST_TIMEOUT_MS, ROUTER_ID_RE, ShApiError, invalidBody } from './shLogic.ts';
import type { ApproveInput, ShHass, ShWriteApi, WriteResult } from './shTypes';

export const SH_WRITE_BASE = '/api/openwrt_router/enterprise/selfhealing/v1';
/** heal_views.ACK_SAVED_CONFIG_IS_RUNNING */
export const ACK_SAVED_CONFIG = 'saved_config_is_running';

type FetchLike = (url: string, init: RequestInit & { headers: Record<string, string> }) => Promise<Response>;

export interface ShWriteDeps {
  fetch?: FetchLike;
  timeoutMs?: number;
}

const CODE_RE = /^[A-Za-z0-9_.:-]{1,64}$/;

function refused(reason: string): ShApiError {
  return new ShApiError(null, 'not_sent', { reason });
}

/** The ticked router tokens as the route takes them (each once, at most 16, the token form); else null. */
function neighbourTokens(v: unknown): string[] | null {
  if (v === undefined) return [];
  if (!Array.isArray(v) || v.length > NEIGHBOURS_MAX) return null;
  if (!v.every(t => typeof t === 'string' && NEIGHBOUR_TOKEN_RE.test(t))) return null;
  return new Set(v).size === v.length ? [...v] : null;
}

type ActionStep = 'preflight' | 'approve' | 'reject' | 'cancel' | 'escalate' | 'release-stuck';

function actionPath(id: string, step: ActionStep): string {
  if (!ACTION_ID_RE.test(id)) throw refused('invalid_action_id');
  return `actions/${id}/${step}`;
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function errorFrom(status: number, body: unknown): ShApiError {
  const b = body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
  const d = b.details && typeof b.details === 'object' ? (b.details as Record<string, unknown>) : {};
  const text = (v: unknown) => (typeof v === 'string' && CODE_RE.test(v) ? v : undefined);
  return new ShApiError(status, text(b.code) ?? '', { field: text(d.field), reason: text(d.reason) });
}

function resultOf(status: number, body: unknown): WriteResult {
  const b = body && typeof body === 'object' ? (body as Record<string, unknown>) : null;
  if (!b || typeof b.ok !== 'boolean' || typeof b.code !== 'string' || !CODE_RE.test(b.code)) throw invalidBody('body', status);
  const a = b.action && typeof b.action === 'object' ? (b.action as Record<string, unknown>) : null;
  const id = a && typeof a.action_id === 'string' && ACTION_ID_RE.test(a.action_id) ? a.action_id : null;
  return { ok: b.ok, code: b.code, actionId: id };
}

export function createShWriteApi(getHass: () => ShHass | null, deps: ShWriteDeps = {}): ShWriteApi {
  const doFetch: FetchLike = deps.fetch ?? ((url, init) => window.fetch(url, init));
  const timeoutMs = deps.timeoutMs ?? REQUEST_TIMEOUT_MS;

  async function post(path: string, payload: Record<string, unknown>): Promise<WriteResult> {
    const hass = getHass();
    const auth = hass?.auth;
    if (!hass || typeof auth?.data?.access_token !== 'string') throw new ShApiError(null, 'not_connected');
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const send = () => doFetch(`${SH_WRITE_BASE}/${path}`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${auth.data?.access_token ?? ''}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      credentials: 'same-origin',
      cache: 'no-store',
      signal: ctrl.signal,
    });
    try {
      let response = await send();
      if (response.status === 401 && typeof auth.refreshAccessToken === 'function') {
        try {
          await auth.refreshAccessToken.call(auth);
          response = await send();
        } catch { /* the 401 stands */ }
      }
      const body = await readJson(response);
      if (!response.ok) throw errorFrom(response.status, body);
      return resultOf(response.status, body);
    } catch (err) {
      // the answer is unknown: the server may or may not have acted; the tab reloads and shows what is stored
      if (ctrl.signal.aborted) throw new ShApiError(null, 'timeout');
      throw err;
    } finally {
      clearTimeout(timer);
    }
  }

  function step(id: string, s: ActionStep): Promise<WriteResult> {
    try {
      return post(actionPath(id, s), {});
    } catch (err) {
      return Promise.reject(err);
    }
  }

  return {
    setMode: (routerId, mode) => {
      if (!ROUTER_ID_RE.test(routerId)) return Promise.reject(refused('invalid_router_id'));
      if (mode !== 'observe' && mode !== 'approval') return Promise.reject(refused('invalid_mode'));
      return post('settings', { router_id: routerId, mode });
    },
    preflight: id => {
      try {
        return post(actionPath(id, 'preflight'), {});
      } catch (err) {
        return Promise.reject(err);
      }
    },
    approve: (id: string, input: ApproveInput) => {
      try {
        const path = actionPath(id, 'approve');
        // the confirmation must be literally true; anything else sends nothing (E3)
        if (input?.savedConfigIsRunning !== true) throw refused('not_acknowledged');
        if (!HASH_RE.test(input.bindingHash) || !HASH_RE.test(input.fingerprint)) throw refused('invalid_ticket');
        const neighbours = neighbourTokens(input.neighboursConfirmed);
        if (neighbours === null) throw refused('invalid_neighbours');
        return post(path, {
          binding_hash: input.bindingHash,
          preflight_fingerprint: input.fingerprint,
          acknowledged: [ACK_SAVED_CONFIG],
          // without ticked routers the body stays as before (the route takes the field as optional)
          ...(neighbours.length > 0 ? { neighbours_confirmed: neighbours } : {}),
        });
      } catch (err) {
        return Promise.reject(err);
      }
    },
    reject: id => step(id, 'reject'),
    cancel: id => step(id, 'cancel'),
    escalate: id => step(id, 'escalate'),
    releaseStuck: id => step(id, 'release-stuck'),
    releaseHold: routerId => {
      // exactly one of a router or the fleet (null); a bad router id never leaves the browser
      if (routerId === null) return post('holds/release', { fleet: true });
      if (!ROUTER_ID_RE.test(routerId)) return Promise.reject(refused('invalid_router_id'));
      return post('holds/release', { router_id: routerId });
    },
    acknowledgeBreaker: (routerId, actionType, component) => {
      if (!ROUTER_ID_RE.test(routerId)) return Promise.reject(refused('invalid_router_id'));
      if (!BREAKER_PART_RE.test(actionType) || !BREAKER_PART_RE.test(component)) return Promise.reject(refused('invalid_breaker_key'));
      return post('breakers/acknowledge', { router_id: routerId, action_type: actionType, component });
    },
  };

}
