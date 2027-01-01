// The Enterprise clients with their own fetch: a read without an answer is
// given up after the limit (brand/readLimit.ts), a request that changes
// something never is (node:test). One row per client, the same checks for all.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createConfigApi } from '../enterprise/config/configApi.ts';
import { ConfigApiError, errorInfo as configError } from '../enterprise/config/configLogic.ts';
import { createDiagApi } from '../enterprise/diagnostics/diagnosticsApi.ts';
import { DiagApiError, errorInfo as diagError } from '../enterprise/diagnostics/diagnosticsLogic.ts';
import { createSecurityApi } from '../enterprise/security/securityApi.ts';
import { SecurityApiError, errorInfo as securityError } from '../enterprise/security/securityLogic.ts';
import { createTmApi } from '../enterprise/timemachine/tmApi.ts';
import { TmApiError, errorInfo as tmError } from '../enterprise/timemachine/tmLogic.ts';
import { createTrafficApi } from '../enterprise/traffic/trafficApi.ts';
import { TrafficApiError, errorInfo as trafficError } from '../enterprise/traffic/trafficLogic.ts';
import { createWifiApi } from '../enterprise/wifi/wifiApi.ts';
import { WifiApiError, errorInfo as wifiError } from '../enterprise/wifi/wifiLogic.ts';
import { READ_LIMIT_MS } from './readLimit.ts';

const LIMIT = 40;
const RID = `rtr_${'a'.repeat(32)}`;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const hass = () => ({
  callApi: async () => { throw new Error('callApi not expected'); },
  user: { is_admin: true },
  auth: { data: { access_token: 'tok-1' } },
});
const ok = () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });

/** read: a GET of the client; write: a request that changes something (null: the client only reads). */
const CLIENTS = [
  { name: 'config', make: createConfigApi, Err: ConfigApiError, info: configError, read: api => api.overview(), write: api => api.driftCheck(RID) },
  { name: 'wifi', make: createWifiApi, Err: WifiApiError, info: wifiError, read: api => api.overview(), write: null },
  { name: 'timemachine', make: createTmApi, Err: TmApiError, info: tmError, read: api => api.timeline({ window: '24h' }), write: null },
  { name: 'traffic', make: createTrafficApi, Err: TrafficApiError, info: trafficError, read: api => api.overview(), write: api => api.updateSettings({ client_sensors: [] }) },
  { name: 'diagnostics', make: createDiagApi, Err: DiagApiError, info: diagError, read: api => api.overview(), write: api => api.updateSettings({ enabled: true }) },
  { name: 'security', make: createSecurityApi, Err: SecurityApiError, info: securityError, read: api => api.overview(), write: api => api.updateSettings({ enabled: true }) },
];

/** A fetch whose answers the test decides; it keeps every call and ends a request with its signal. */
function network() {
  const calls = [];
  let answer = () => new Promise(() => {});
  const fetch = (url, init) => {
    const call = { url, init, aborted: false };
    calls.push(call);
    return new Promise((resolve, reject) => {
      init.signal?.addEventListener('abort', () => {
        call.aborted = true;
        reject(Object.assign(new Error('aborted'), { name: 'AbortError' }));
      });
      Promise.resolve(answer(call)).then(resolve, reject);
    });
  };
  return { calls, fetch, set: next => { answer = next; } };
}

for (const c of CLIENTS) {
  test(`${c.name}: a read without an answer ends after the limit with a plain sentence and "try again"`, async () => {
    const net = network();
    const api = c.make(hass, { fetch: net.fetch, readLimitMs: LIMIT });
    const started = Date.now();
    await assert.rejects(c.read(api), err => {
      assert.ok(err instanceof c.Err, 'the client\'s own error');
      assert.equal(err.status, 408);
      assert.equal(err.code, 'timeout');
      const info = c.info(err);
      assert.match(info.message, /Home Assistant braucht zu lange für die Antwort/);
      assert.equal(info.retry, true);
      assert.doesNotMatch(info.message, /HTTP|408/);
      return true;
    });
    assert.ok(Date.now() - started < 2_000, 'the limit ends it, not the test');
    assert.equal(net.calls.length, 1, 'one request, not repeated by itself');
    assert.equal(net.calls[0].init.method, 'GET');
    assert.equal(net.calls[0].aborted, true, 'the request itself is ended, nothing stays open');
  });

  test(`${c.name}: an answer just before the limit counts, one after it is dropped, the next read works`, async () => {
    const net = network();
    const api = c.make(hass, { fetch: net.fetch, readLimitMs: LIMIT });
    const late = ms => () => sleep(ms).then(ok);
    net.set(late(5));
    // whatever the parser makes of an empty body: it is not the limit that ends the read
    await c.read(api).catch(err => assert.notEqual(err.status, 408, 'in time'));
    net.set(late(150));
    await assert.rejects(c.read(api), err => err.status === 408);
    await sleep(200); // the late answer arrives now: nobody listens, nothing is thrown
    net.set(ok);
    await c.read(api).catch(err => assert.notEqual(err.status, 408, 'the read after a timeout is a fresh one'));
    assert.equal(net.calls.length, 3);
  });

  if (c.write) {
    test(`${c.name}: a request that changes something is never given up by the panel`, async () => {
      const net = network();
      const api = c.make(hass, { fetch: net.fetch, readLimitMs: LIMIT });
      let ended = false;
      void c.write(api).then(() => { ended = true; }, () => { ended = true; });
      await sleep(LIMIT * 4);
      assert.equal(ended, false, 'still waiting for the answer');
      assert.equal(net.calls.length, 1);
      assert.equal(net.calls[0].init.method, 'POST');
      assert.equal(net.calls[0].init.signal, undefined, 'no signal: the panel cannot end it');
      assert.equal(net.calls[0].aborted, false);
    });
  }

  test(`${c.name}: without a token the read goes through hass.callApi and has the same limit`, async () => {
    const quiet = { callApi: () => new Promise(() => {}), user: { is_admin: true }, auth: {} };
    const api = c.make(() => quiet, { fetch: () => { throw new Error('fetch not expected'); }, readLimitMs: LIMIT });
    await assert.rejects(c.read(api), err => err instanceof c.Err && err.status === 408);
  });
}

test('the limit is the same as for the rest of the panel: 90 seconds', () => {
  assert.equal(READ_LIMIT_MS, 90_000);
});
