/**
 * configApi.ts — client of /api/openwrt_topology/config/* (plan 7.5, R1–R25).
 *
 * Bearer fetch on the same origin (HA's token from hass.auth); a 401 is
 * retried once after a token refresh (own copy of the panel's refresh,
 * LÜCKE L9 — api.ts stays unchanged). Without a token the JSON routes fall
 * back to hass.callApi; the download (R17) needs the token and refuses.
 *
 * Errors become ConfigApiError(status, code, retryable, details): the
 * server's `message` is never kept. Nothing is logged or stored.
 */

import {
  ConfigApiError,
  approveBody,
  parseAclOffer,
  parseApproval,
  parseApprovals,
  parseDiff,
  parseDriftState,
  parseManualBackup,
  parseOverview,
  parseRestorePlan,
  parseRouterDetail,
  parseVersion,
  parseVersions,
  parseContentDisposition,
  safeFilename,
  sanitizeNote,
} from './configLogic.ts';
import { errorStatus } from '../../brand/plainError.ts';
import { limitRead, READ_LIMIT_MS } from '../../brand/readLimit.ts';
import { parseComparison, parseConvert, parseDeletePlan, parseEncryption } from './configArchive.ts';
import type { ConfigApi, ConfigHass, ExportArtifact } from './configTypes';

export const CONFIG_BASE = '/api/openwrt_topology/config';

const enc = encodeURIComponent;

function query(q: Record<string, string | number | undefined>): string {
  const parts = Object.entries(q)
    .filter(([, v]) => v !== undefined && v !== '')
    .map(([k, v]) => `${enc(k)}=${enc(String(v))}`);
  return parts.length ? `?${parts.join('&')}` : '';
}

/** Route paths below CONFIG_BASE; every id is URI-encoded. */
export const configPaths = {
  overview: () => 'overview',
  router: (rid: string) => `routers/${enc(rid)}`,
  versions: (rid: string, q: { limit?: number; since?: string } = {}) =>
    `routers/${enc(rid)}/versions${query({ limit: q.limit, since: q.since })}`,
  version: (bid: string) => `versions/${enc(bid)}`,
  backup: (rid: string) => `routers/${enc(rid)}/backup`,
  validate: (bid: string) => `versions/${enc(bid)}/validate`,
  protect: (bid: string) => `versions/${enc(bid)}/protect`,
  diff: (rid: string, from: string, to: string) => `routers/${enc(rid)}/diff${query({ from, to })}`,
  drift: (rid: string) => `routers/${enc(rid)}/drift`,
  driftCheck: (rid: string) => `routers/${enc(rid)}/drift/check`,
  driftAck: (rid: string, driftId: string) => `routers/${enc(rid)}/drift/${enc(driftId)}/ack`,
  restoreCheck: (bid: string) => `versions/${enc(bid)}/restore-check`,
  exportRequest: (bid: string) => `versions/${enc(bid)}/export`,
  approvals: (rid?: string) => `approvals${query({ router_id: rid })}`,
  approve: (aid: string) => `approvals/${enc(aid)}/approve`,
  reject: (aid: string) => `approvals/${enc(aid)}/reject`,
  download: (aid: string) => `approvals/${enc(aid)}/download`,
  aclOffer: (rid: string) => `routers/${enc(rid)}/acl-offer`,
  sshPin: (rid: string, op: 'confirm' | 'reset') => `routers/${enc(rid)}/ssh-pin/${enc(op)}`,
  execute: (aid: string) => `approvals/${enc(aid)}/execute`,
  note: (bid: string) => `versions/${enc(bid)}/note`,
  remove: (bid: string) => `versions/${enc(bid)}/delete`,
  compare: (left: string, right: string) => `compare${query({ left, right })}`,
  encryption: () => 'encryption',
  encryptionStep: (step: 'prepare' | 'confirm' | 'unlock' | 'lock' | 'disable' | 'convert') => `encryption/${enc(step)}`,
};

type Method = 'GET' | 'POST';
type FetchLike = (url: string, init: RequestInit & { headers: Record<string, string> }) => Promise<Response>;

export interface ConfigApiDeps {
  fetch?: FetchLike;
  /** How long a read may stay without an answer; reads only (brand/readLimit.ts). */
  readLimitMs?: number;
  /** Hands the file to the browser; default: short-lived object URL + <a download>. */
  saveBlob?: (blob: Blob, filename: string) => void;
}

/** Default save: object URL lives only until the click has been handled. */
export function saveBlobInBrowser(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.rel = 'noopener';
  a.style.display = 'none';
  document.body.appendChild(a);
  try {
    a.click();
  } finally {
    a.remove();
    // Revoke after the browser has started the download (immediate revoke
    // cancels it in some browsers).
    setTimeout(() => URL.revokeObjectURL(url), 1_000);
  }
}

function token(hass: ConfigHass): string | undefined {
  return hass.auth?.data?.access_token;
}

async function refreshToken(hass: ConfigHass): Promise<boolean> {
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
function errorFrom(status: number | null, body: unknown, retryAfter: string | null): ConfigApiError {
  const b = body && typeof body === 'object' ? (body as Record<string, unknown>) : {};
  const details = b.details && typeof b.details === 'object' ? (b.details as Record<string, unknown>) : {};
  // whole seconds only: a date or nonsense must not become a made-up wait
  const ra = retryAfter !== null && /^\d{1,5}$/.test(retryAfter.trim()) ? Number(retryAfter) : NaN;
  return new ConfigApiError(
    status,
    typeof b.code === 'string' ? b.code : '',
    b.retryable === true,
    {
      state: typeof details.state === 'string' ? details.state : undefined,
      reason: typeof details.reason === 'string' ? details.reason : undefined,
    },
    Number.isFinite(ra) ? ra : null,
  );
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
    if (typeof e.status_code === 'number') return errorFrom(e.status_code, e.body, null);
  }
  return err;
}

/**
 * True when nobody knows whether the version was made: the connection broke,
 * a proxy gave up (5xx without a code of the integration), or Home Assistant
 * failed in a way it did not expect, maybe after storing it.
 */
function isBackupUnconfirmed(err: unknown): boolean {
  if (!(err instanceof ConfigApiError)) return true;
  return err.status !== null && err.status >= 500 && (err.code === '' || err.code === 'internal');
}

/** A list that is not there is a failed read, not an empty list ("no routers", "no versions"). */
function withList(raw: unknown, key: 'routers' | 'versions'): unknown {
  if (!Array.isArray((raw as Record<string, unknown> | null)?.[key])) throw new ConfigApiError(200, 'bad_answer', true, {}, null);
  return raw;
}

export function createConfigApi(getHass: () => ConfigHass | null, deps: ConfigApiDeps = {}): ConfigApi {
  const doFetch: FetchLike = deps.fetch ?? ((url, init) => window.fetch(url, init));
  const limitMs = deps.readLimitMs ?? READ_LIMIT_MS;
  const save = deps.saveBlob ?? saveBlobInBrowser;

  function hassOrThrow(): ConfigHass {
    const hass = getHass();
    if (!hass) throw new ConfigApiError(null, 'not_connected', true, {}, null);
    return hass;
  }

  async function send(hass: ConfigHass, method: Method, path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
    const t = token(hass);
    const headers: Record<string, string> = { Authorization: `Bearer ${t ?? ''}` };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    return doFetch(`${CONFIG_BASE}/${path}`, {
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
    if (!response.ok) {
      throw errorFrom(response.status, await readJson(response), response.headers.get('Retry-After'));
    }
    return response;
  }

  /** A read without an answer is given up after the limit; a request that changes something never is. */
  const json = (method: Method, path: string, body?: unknown): Promise<unknown> => method === 'GET'
    ? limitRead(signal => request(method, path, body, signal), () => new ConfigApiError(408, 'timeout', true, {}, null), limitMs)
    : request(method, path, body);

  async function request(method: Method, path: string, body?: unknown, signal?: AbortSignal): Promise<unknown> {
    const hass = hassOrThrow();
    if (token(hass) === undefined) {
      try {
        return await hass.callApi<unknown>(method, `openwrt_topology/config/${path}`,
          body as Record<string, unknown> | undefined);
      } catch (err) {
        throw callApiError(err);
      }
    }
    return readJson(await authorised(method, path, body, signal));
  }

  const post = (path: string, body: Record<string, unknown> = {}) => json('POST', path, body);

  return {
    overview: async () => parseOverview(withList(await json('GET', configPaths.overview()), 'routers')),
    router: async rid => parseRouterDetail(await json('GET', configPaths.router(rid))),
    versions: async (rid, q) => parseVersions(withList(await json('GET', configPaths.versions(rid, q)), 'versions')),
    version: async bid => parseVersion(await json('GET', configPaths.version(bid))),
    backup: async (rid, note) => {
      const clean = note !== undefined ? sanitizeNote(note) : '';
      let raw: unknown;
      try {
        raw = await post(configPaths.backup(rid), clean ? { note: clean } : {});
      } catch (err) {
        throw isBackupUnconfirmed(err) ? new ConfigApiError(errorStatus(err), 'unconfirmed', false, {}, null) : err;
      }
      const made = parseManualBackup(raw);
      if (!made) throw new ConfigApiError(200, 'unconfirmed', false, {}, null);
      return made;
    },
    validate: async bid => parseVersion(await post(configPaths.validate(bid))),
    protect: async (bid, value) => parseVersion(await post(configPaths.protect(bid), { protected: value })),
    diff: async (rid, from, to) => parseDiff(await json('GET', configPaths.diff(rid, from, to))),
    drift: async rid => parseDriftState(await json('GET', configPaths.drift(rid))),
    driftCheck: async rid => parseDriftState(await post(configPaths.driftCheck(rid))),
    driftAck: async (rid, driftId, state, note) => {
      const clean = note !== undefined ? sanitizeNote(note) : '';
      return parseDriftState(await post(configPaths.driftAck(rid, driftId), clean ? { state, note: clean } : { state }));
    },
    restoreCheck: async bid => parseRestorePlan(await post(configPaths.restoreCheck(bid))),
    requestExport: async (bid, artifact?: ExportArtifact) =>
      parseApproval(await post(configPaths.exportRequest(bid), artifact ? { artifact } : {})),
    approvals: async rid => parseApprovals(await json('GET', configPaths.approvals(rid))),
    approve: async (aid, options) => parseApproval(await post(configPaths.approve(aid), approveBody(options))),
    reject: async (aid, reason) => {
      const clean = reason !== undefined ? sanitizeNote(reason) : '';
      return parseApproval(await post(configPaths.reject(aid), clean ? { reason: clean } : {}));
    },
    download: async aid => {
      const hass = hassOrThrow();
      if (token(hass) === undefined) throw new ConfigApiError(null, 'no_token', false, {}, null);
      const response = await authorised('POST', configPaths.download(aid), {});
      const type = response.headers.get('Content-Type');
      const filename = safeFilename(parseContentDisposition(response.headers.get('Content-Disposition')), type);
      const blob = await response.blob();
      save(blob, filename);
      return { filename, sizeBytes: blob.size };
    },
    aclOffer: async rid => parseAclOffer(await post(configPaths.aclOffer(rid))),
    sshPin: async (rid, op) => parseApproval(await post(configPaths.sshPin(rid, op))),
    execute: async aid => {
      const r = (await post(configPaths.execute(aid))) as Record<string, unknown> | null;
      return { done: r?.done === true };
    },
    setNote: async (bid, note) => parseVersion(await post(configPaths.note(bid), { note: sanitizeNote(note) })),
    requestDelete: async bid => parseDeletePlan(await post(configPaths.remove(bid))),
    compare: async (left, right) => parseComparison(await json('GET', configPaths.compare(left, right))),
    encryption: async () => parseEncryption(await json('GET', configPaths.encryption())),
    // Passphrase and code go into the request body only: never into a path, a log or the browser's storage.
    encryptionPrepare: async passphrase => {
      const raw = await post(configPaths.encryptionStep('prepare'), { passphrase });
      const code = (raw as Record<string, unknown> | null)?.recovery_code;
      // Without the code the setup cannot be finished, so an answer without one is a failure.
      if (typeof code !== 'string' || code === '') throw new ConfigApiError(200, 'internal', true, {}, null);
      return { status: parseEncryption(raw), recoveryCode: code };
    },
    encryptionConfirm: async (passphrase, recoveryCode) =>
      parseEncryption(await post(configPaths.encryptionStep('confirm'), { passphrase, recovery_code: recoveryCode })),
    encryptionUnlock: async secret => parseEncryption(await post(configPaths.encryptionStep('unlock'), { secret })),
    encryptionLock: async () => parseEncryption(await post(configPaths.encryptionStep('lock'))),
    encryptionDisable: async () => parseEncryption(await post(configPaths.encryptionStep('disable'))),
    encryptionConvert: async () => parseConvert(await post(configPaths.encryptionStep('convert'))),
  };
}
