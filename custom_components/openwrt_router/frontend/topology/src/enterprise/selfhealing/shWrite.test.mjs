// The write client of the Self-Healing tab (node:test): shWriteApi.ts is the
// only file that sends POST (source scan in shApi.test.mjs). Here: what it
// sends, and that it sends NOTHING for what can never be right (an approval
// without the confirmation, a bad id, a bad ticket, no login).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ACK_SAVED_CONFIG, SH_WRITE_BASE, createShWriteApi } from './shWriteApi.ts';
import { ShApiError } from './shLogic.ts';

const here = dirname(fileURLToPath(import.meta.url));
const R = JSON.parse(readFileSync(join(here, 'shFixtureReleased.json'), 'utf8'));
const WAITING = R.detail_waiting.body.action;
const ID = WAITING.action_id;
const ROUTER = WAITING.router_id;
const HASH = WAITING.approval.binding_hash;
const FP = WAITING.state_fingerprint;

function response(status, body) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function world({ answers = [], token = 'tok', refresh = true } = {}) {
  const calls = [];
  let refreshed = 0;
  const hass = token === null ? {} : {
    auth: { data: { access_token: token }, refreshAccessToken: refresh ? async () => { refreshed += 1; } : undefined },
  };
  const fetch = async (url, init) => {
    calls.push({ url, ...init, body: init.body === undefined ? undefined : JSON.parse(init.body) });
    const a = answers.shift() ?? { status: 200, body: { ok: true, code: 'ok' } };
    return response(a.status, a.body);
  };
  return { api: createShWriteApi(() => hass, { fetch }), calls, refreshed: () => refreshed };
}

const notSent = reason => err => err instanceof ShApiError && err.code === 'not_sent' && err.details.reason === reason;

test('the fixture has a waiting approval with ticket and preflight fingerprint', () => {
  assert.match(ID, /^rem_[0-9a-f]{32}$/);
  assert.match(ROUTER, /^rtr_[0-9a-f]{32}$/);
  assert.match(HASH, /^[0-9a-f]{64}$/);
  assert.match(FP, /^[0-9a-f]{64}$/);
});

test('the four requests: POST, JSON body, bearer, to the C2-E routes', async () => {
  const w = world({ answers: [
    R.settings_saved, R.preflight_started, { status: 200, body: { ok: true, code: 'approved' } }, { status: 200, body: { ok: true, code: 'rejected_by_admin' } },
  ] });
  await w.api.setMode(ROUTER, 'approval');
  await w.api.preflight(ID);
  await w.api.approve(ID, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true });
  await w.api.reject(ID);
  assert.deepEqual(w.calls.map(c => [c.method, c.url.slice(SH_WRITE_BASE.length + 1), c.body]), [
    ['POST', 'settings', { router_id: ROUTER, mode: 'approval' }],
    ['POST', `actions/${ID}/preflight`, {}],
    ['POST', `actions/${ID}/approve`, { binding_hash: HASH, preflight_fingerprint: FP, acknowledged: [ACK_SAVED_CONFIG] }],
    ['POST', `actions/${ID}/reject`, {}],
  ]);
  for (const c of w.calls) {
    assert.equal(c.headers.Authorization, 'Bearer tok');
    assert.equal(c.headers['Content-Type'], 'application/json');
    assert.equal(c.credentials, 'same-origin');
    assert.ok(c.signal instanceof AbortSignal);
  }
  assert.equal(ACK_SAVED_CONFIG, 'saved_config_is_running');
});

test('C2-H: the admin steps: POST, exact bodies, to the C2-H routes; bad ids or keys never leave the browser', async () => {
  const w = world();
  await w.api.cancel(ID);
  await w.api.escalate(ID);
  await w.api.releaseStuck(ID);
  await w.api.releaseHold(ROUTER);
  await w.api.releaseHold(null);
  await w.api.acknowledgeBreaker(ROUTER, 'service.restart', 'router:router');
  assert.deepEqual(w.calls.map(c => [c.method, c.url.slice(SH_WRITE_BASE.length + 1), c.body]), [
    ['POST', `actions/${ID}/cancel`, {}],
    ['POST', `actions/${ID}/escalate`, {}],
    ['POST', `actions/${ID}/release-stuck`, {}],
    ['POST', 'holds/release', { router_id: ROUTER }],
    ['POST', 'holds/release', { fleet: true }],
    ['POST', 'breakers/acknowledge', { router_id: ROUTER, action_type: 'service.restart', component: 'router:router' }],
  ]);
  const n = w.calls.length;
  await assert.rejects(w.api.cancel('rem_1'), notSent('invalid_action_id'));
  await assert.rejects(w.api.releaseHold('rtr_x'), notSent('invalid_router_id'));
  await assert.rejects(w.api.acknowledgeBreaker(ROUTER, 'Service Restart', 'router:router'), notSent('invalid_breaker_key'));
  await assert.rejects(w.api.acknowledgeBreaker(ROUTER, 'service.restart', ''), notSent('invalid_breaker_key'));
  assert.equal(w.calls.length, n);
});

test('an approval without the ticked confirmation sends nothing', async () => {
  const w = world();
  for (const ack of [false, undefined, null, 'true', 1]) {
    await assert.rejects(w.api.approve(ID, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: ack }), notSent('not_acknowledged'));
  }
  await assert.rejects(w.api.approve(ID, undefined), notSent('not_acknowledged'));
  assert.equal(w.calls.length, 0);
});

test('a bad id, mode or ticket never leaves the browser', async () => {
  const w = world();
  for (const bad of ['', 'rem_1', `${ID}/../x`, '../settings', `rem_${'G'.repeat(32)}`, ROUTER]) {
    await assert.rejects(w.api.preflight(bad), notSent('invalid_action_id'), bad);
    await assert.rejects(w.api.reject(bad), notSent('invalid_action_id'), bad);
    await assert.rejects(w.api.approve(bad, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true }), notSent('invalid_action_id'), bad);
  }
  await assert.rejects(w.api.setMode('rtr_x', 'approval'), notSent('invalid_router_id'));
  await assert.rejects(w.api.setMode(ROUTER, 'auto_heal'), notSent('invalid_mode'));
  for (const h of ['', 'x', HASH.toUpperCase(), `${HASH}0`]) {
    await assert.rejects(w.api.approve(ID, { bindingHash: h, fingerprint: FP, savedConfigIsRunning: true }), notSent('invalid_ticket'));
    await assert.rejects(w.api.approve(ID, { bindingHash: HASH, fingerprint: h, savedConfigIsRunning: true }), notSent('invalid_ticket'));
  }
  assert.equal(w.calls.length, 0);
});

test('without a login nothing is sent', async () => {
  const w = world({ token: null });
  await assert.rejects(w.api.preflight(ID), err => err instanceof ShApiError && err.code === 'not_connected');
  assert.equal(w.calls.length, 0);
});

test('the server answers become ShApiError with code and reason only (the real 409, 400, 404)', async () => {
  const w = world({ answers: [R.approve_stale, R.approve_no_ack, R.unknown_action] });
  const input = { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true };
  await assert.rejects(w.api.approve(ID, input), err => err.status === 409 && err.code === 'refused' && err.details.reason === R.approve_stale.body.details.reason);
  await assert.rejects(w.api.approve(ID, input), err => err.status === 400 && err.code === 'invalid_request' && err.details.field === R.approve_no_ack.body.details.field);
  await assert.rejects(w.api.reject(ID), err => err.status === 404 && err.code === 'unknown_action');
  assert.equal(R.approve_stale.body.details.reason, 'binding_changed');
});

test('a 401 is retried once after a token refresh; a 200 with the wrong shape is invalid_body', async () => {
  const w = world({ answers: [{ status: 401, body: {} }, R.settings_saved] });
  const r = await w.api.setMode(ROUTER, 'approval');
  assert.equal(w.refreshed(), 1);
  assert.equal(w.calls.length, 2);
  assert.deepEqual(r, { ok: true, code: R.settings_saved.body.code, actionId: null });
  const w2 = world({ answers: [{ status: 200, body: { code: 'x' } }] });
  await assert.rejects(w2.api.reject(ID), err => err.code === 'invalid_body');
});

test('the preflight answer carries the id of the new record', async () => {
  const w = world({ answers: [R.preflight_started] });
  const r = await w.api.preflight(ID);
  assert.equal(r.ok, true);
  assert.equal(r.code, R.preflight_started.body.code);
  assert.match(r.actionId, /^rem_[0-9a-f]{32}$/);
});
