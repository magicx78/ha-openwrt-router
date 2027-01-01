/**
 * securityApi.ts — client of /api/openwrt_topology/security/*.
 *
 * Bearer fetch on the same origin (HA's token from hass.auth); a 401 is
 * retried once after a token refresh (own copy of the panel's refresh, like
 * configApi.ts; api.ts stays unchanged). Without a token the JSON routes
 * fall back to hass.callApi.
 *
 * Errors become SecurityApiError(status, code, details): the server's
 * `message` is never kept. Nothing is logged or stored. Query strings carry
 * only the backend's own overview filters (including `client`); no path
 * carries an identity: the admin device routes send the MAC in the JSON
 * body (paths end up in proxy access logs).
 */

import {
  CATEGORIES,
  SecurityApiError,
  isRealMac,
  parseIncident,
  parseIncidentDetail,
  parseDetectionsView,
  parseOverview,
  parseSettingsView,
} from './securityLogic.ts';
import { limitRead, READ_LIMIT_MS } from '../../brand/readLimit.ts';
import type {
  IncidentStatus,
  OverviewFilters,
  SecurityApi,
  SecurityHass,
  SettingsUpdate,
} from './securityTypes';

export const SECURITY_BASE = '/api/openwrt_topology/security';

const enc = encodeURIComponent;

const EPOCH_MAX = 4_102_444_800;
const TOKEN_RE = /^[A-Za-z0-9_.:-]{1,64}$/;
const CLIENT_REF_RE = /^cli_[A-Za-z0-9_-]{1,60}$/;
const INCIDENT_RE = /^sec_[A-Za-z0-9_-]{1,60}$/;
const SEVERITIES: ReadonlySet<string> = new Set(['info', 'warning', 'critical']);

function epoch(v: unknown): string | null {
  return typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= EPOCH_MAX ? String(Math.floor(v)) : null;
}

/**
 * Query string of the overview. Only the backend's keys are sent and every
 * value is checked first; an unusable value is dropped, not sent.
 */
export function overviewQuery(f: OverviewFilters = {}): string {
  const q: Array<[string, string]> = [];
  const since = epoch(f.since);
  const until = epoch(f.until);
  if (since !== null) q.push(['since', since]);
  if (until !== null) q.push(['until', until]);
  if (f.routerId && TOKEN_RE.test(f.routerId)) q.push(['router_id', f.routerId]);
  if (f.client && (CLIENT_REF_RE.test(f.client) || isRealMac(f.client))) q.push(['client', f.client]);
  if (f.category && CATEGORIES.includes(f.category)) q.push(['category', f.category]);
  if (f.severity && SEVERITIES.has(f.severity)) q.push(['severity', f.severity]);
  if (typeof f.limit === 'number' && Number.isInteger(f.limit) && f.limit >= 1 && f.limit <= 500) {
    q.push(['limit', String(f.limit)]);
  }
  return q.length ? `?${q.map(([k, v]) => `${enc(k)}=${enc(v)}`).join('&')}` : '';
}

function badInput(field: string): SecurityApiError {
  return new SecurityApiError(400, 'invalid_request', { field });
}

function checkedIncident(id: string): string {
  if (!INCIDENT_RE.test(id)) throw badInput('incident_id');
  return enc(id);
}

function checkedMac(mac: string): string {
  if (!isRealMac(mac)) throw badInput('mac');
  return mac;
}

/** Route paths below SECURITY_BASE. */
export const securityPaths = {
  overview: (f: OverviewFilters = {}) => `overview${overviewQuery(f)}`,
  incident: (id: string) => `incidents/${checkedIncident(id)}`,
  incidentStatus: (id: string) => `incidents/${checkedIncident(id)}/status`,
  detections: () => 'detections',
  settings: () => 'settings',
  deviceConfirm: () => 'devices/confirm',
  deviceName: () => 'devices/name',
};

type Method = 'GET' | 'POST';
type FetchLike = (url: string, init: RequestInit & { headers: Record<string, string> }) => Promise<Response>;

export interface SecurityApiDeps {
  fetch?: FetchLike;
  /** How long a read may stay without an answer; reads only (brand/readLimit.ts). */
  readLimitMs?: number;
}

function token(hass: SecurityHass): string | undefined {
  return hass.auth?.data?.access_token;
}

async function refreshToken(hass: SecurityHass): Promise<boolean> {
  const refresh = hass.auth?.refreshAccessToken;
  if (typeof refresh !== 'function') return false;
  try {
    await refresh.call(hass.auth);
    return true;
  } catch {
    return false;
  }
}

/** Build the error from status + JSON body; the body's `message` is dropped. */
function errorFrom(status: number | null, body: unknown): SecurityApiError {
  const b = body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
  const d = b.details && typeof b.details === 'object' ? (b.details as Record<string, unknown>) : {};
  return new SecurityApiError(status, typeof b.code === 'string' ? b.code : '', {
    field: typeof d.field === 'string' ? d.field : undefined,
    reason: typeof d.reason === 'string' ? d.reason : undefined,
  });
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/** hass.callApi rejects with { status_code, body }; map it like a fetch error. */
function callApiError(err: unknown): unknown {
  if (err && typeof err === 'object' && !(err instanceof Error)) {
    const e = err as { status_code?: unknown; body?: unknown };
    if (typeof e.status_code === 'number') return errorFrom(e.status_code, e.body);
  }
  return err;
}

export function createSecurityApi(getHass: () => SecurityHass | null, deps: SecurityApiDeps = {}): SecurityApi {
  const doFetch: FetchLike = deps.fetch ?? ((url, init) => window.fetch(url, init));
  const limitMs = deps.readLimitMs ?? READ_LIMIT_MS;

  function hassOrThrow(): SecurityHass {
    const hass = getHass();
    if (!hass) throw new SecurityApiError(null, 'not_connected');
    return hass;
  }

  async function send(hass: SecurityHass, method: Method, path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
    const headers: Record<string, string> = { Authorization: `Bearer ${token(hass) ?? ''}` };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    return doFetch(`${SECURITY_BASE}/${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: 'same-origin',
      cache: 'no-store',
      ...(signal ? { signal } : {}),
    });
  }

  /** One authorised request; a 401 is retried once after a token refresh. */
  async function authorised(method: Method, path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
    const hass = hassOrThrow();
    if (hass.auth?.expired) await refreshToken(hass);
    let response = await send(hass, method, path, body, signal);
    if (response.status === 401 && (await refreshToken(hass))) {
      response = await send(hass, method, path, body, signal);
    }
    if (!response.ok) throw errorFrom(response.status, await readJson(response));
    return response;
  }

  /** A read without an answer is given up after the limit; a request that changes something never is. */
  const json = (method: Method, path: string, body?: unknown): Promise<unknown> => method === 'GET'
    ? limitRead(signal => request(method, path, body, signal), () => new SecurityApiError(408, 'timeout'), limitMs)
    : request(method, path, body);

  async function request(method: Method, path: string, body?: unknown, signal?: AbortSignal): Promise<unknown> {
    const hass = hassOrThrow();
    if (token(hass) === undefined) {
      try {
        return await hass.callApi<unknown>(method, `openwrt_topology/security/${path}`,
          body as Record<string, unknown> | undefined);
      } catch (err) {
        throw callApiError(err);
      }
    }
    return readJson(await authorised(method, path, body, signal));
  }

  return {
    overview: async filters => parseOverview(await json('GET', securityPaths.overview(filters))),
    incident: async id => {
      const d = parseIncidentDetail(await json('GET', securityPaths.incident(id)));
      if (!d) throw new SecurityApiError(200, 'invalid_response');
      return d;
    },
    detections: async () => parseDetectionsView(await json('GET', securityPaths.detections())),
    settings: async () => parseSettingsView(await json('GET', securityPaths.settings())),
    updateSettings: async (update: SettingsUpdate) =>
      parseSettingsView(await json('POST', securityPaths.settings(), update)),
    setIncidentStatus: async (id: string, status: IncidentStatus) => {
      const r = (await json('POST', securityPaths.incidentStatus(id), { status })) as Record<string, unknown> | null;
      const inc = parseIncident(r?.incident);
      if (!inc) throw new SecurityApiError(200, 'invalid_response');
      return inc;
    },
    confirmDevice: async (mac, name) => {
      const body = name !== undefined ? { mac: checkedMac(mac), name } : { mac: checkedMac(mac) };
      await json('POST', securityPaths.deviceConfirm(), body);
    },
    setDeviceName: async (mac, name) => {
      await json('POST', securityPaths.deviceName(), { mac: checkedMac(mac), name });
    },
  };
}
