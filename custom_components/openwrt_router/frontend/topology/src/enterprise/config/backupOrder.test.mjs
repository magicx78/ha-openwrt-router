// A backup started by hand, from the HTTP answer to what both views show: the
// real client (configApi.ts) with a fake fetch, and a clock in the test's hand.
import { before, test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../../node_modules/.cache/backup-order-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { backupAll, mergeRuns, missingRouters } from '../../backups/BackupsCard';",
        "export { createConfigApi } from './configApi';",
        "export { backupLockedUntil } from './backupLock';",
        "export { orderBackup } from './backupOrder';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' }, loader: { '.css': 'text' },
    plugins: [{ name: 'inline-css', setup(b) { b.onResolve({ filter: /\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')) })); } }],
  });
  M = await import(pathToFileURL(outFile).href);
});

const ID = `bkp_${'0a1b2c3d'.repeat(4)}`;
const OK = { backup_id: ID, created: true, status: 'ok' };
const A = { routerId: 'rtr_a', name: 'Router A' };
const B = { routerId: 'rtr_b', name: 'Router B' };
const C = { routerId: 'rtr_c', name: 'Router C' };
const hass = { user: { is_admin: true }, auth: { data: { access_token: 't' } }, callApi: async () => assert.fail('no callApi') };
const json = (body, status = 200, headers = {}) => new Response(JSON.stringify(body), { status, headers });
const tooEarly = (headers = { 'Retry-After': '30' }) => json({ code: 'rate_limited', retryable: true }, 429, headers);

/** The real client; `answer(routerId, n)` gives the HTTP answer, `sent` the orders that left. */
function client(answer) {
  const sent = [];
  const api = M.createConfigApi(() => hass, {
    fetch: async url => {
      const id = /routers\/([^/]+)\/backup$/.exec(url)[1];
      sent.push(id);
      return answer(id, sent.length);
    },
  });
  return { api, sent };
}
const run = (api, routers, now) => M.backupAll(api, routers, () => {}, now);
const kinds = r => r.open.map(o => [o.router.routerId, o.kind]);

test('only a confirmed new version counts as backed up', async () => {
  const { api, sent } = client(() => json({ ...OK, version: {} }));
  const r = await run(api, [A]);
  assert.deepEqual([r.done, r.open, sent.length], [1, [], 1]);
});

const UNCLEAR = {
  'HTML': () => new Response('<html>Login geheim</html>', { status: 200 }),
  'an empty body': () => new Response('', { status: 200 }),
  '204': () => new Response(null, { status: 204 }),
  '{}': () => json({}),
  'null': () => json(null),
  'a list': () => json([OK]),
  'a text': () => json('ok'),
  'no status': () => json({ backup_id: ID, created: true }),
  'an unknown status': () => json({ ...OK, status: 'garbage' }),
  'a status of Object.prototype': () => json({ ...OK, status: 'constructor' }),
  'no id': () => json({ created: true, status: 'ok' }),
  'an empty id': () => json({ ...OK, backup_id: '' }),
  'a broken id': () => json({ ...OK, backup_id: 'bkp_1' }),
  'the id of something else': () => json({ ...OK, backup_id: ID.replace('bkp_', 'rtr_') }),
  'no created': () => json({ backup_id: ID, status: 'ok' }),
  'created: false': () => json({ ...OK, created: false }),
  'created as text': () => json({ ...OK, created: 'true' }),
  'failed without an id': () => json({ status: 'failed', created: true }),
  'a proxy that gave up (504)': () => new Response('<html>geheim</html>', { status: 504 }),
  'a proxy that gave up (502)': () => new Response('', { status: 502 }),
  'an error of Home Assistant nobody expected': () => json({ code: 'internal' }, 500),
  'a broken connection': () => { throw new TypeError('Failed to fetch geheim'); },
};
for (const [name, answer] of Object.entries(UNCLEAR)) {
  test(`unclear, never a success and never sent twice: ${name}`, async () => {
    const { api, sent } = client(id => (id === A.routerId ? answer() : json(OK)));
    const r = await run(api, [A, B]);
    assert.deepEqual([r.done, kinds(r)], [1, [[A.routerId, 'unclear']]], 'B is backed up all the same');
    assert.deepEqual(sent, [A.routerId, B.routerId]);
    assert.match(r.open[0].message, /nicht bestätigt/);
    assert.doesNotMatch(r.open[0].message, /geheim|html|garbage/);
    assert.deepEqual(M.missingRouters(r), [], 'not offered as "missing": it may be there already');
  });
}

test('partial, failed and refused are three different things', async () => {
  const answers = { [A.routerId]: json({ ...OK, status: 'partial' }), [B.routerId]: json({ ...OK, status: 'failed' }),
    [C.routerId]: json({ code: 'operation_timeout', retryable: true }, 504) };
  const { api } = client(id => answers[id]);
  const r = await run(api, [A, B, C]);
  assert.equal(r.done, 0);
  assert.deepEqual(kinds(r), [[A.routerId, 'partial'], [B.routerId, 'failed'], [C.routerId, 'refused']]);
  assert.match(r.open[0].message, /Nur ein Teil/);
  assert.doesNotMatch(r.open[1].message, /Nur ein Teil/);
  assert.match(r.open[1].message, /fehlgeschlagen/);
  assert.match(r.open[2].message, /Zeitüberschreitung/, 'an answer of the server with its code is no unclear one');
  assert.deepEqual(M.missingRouters(r), [A, B, C]);
});

test('without a token (hass.callApi) the same rules hold', async () => {
  const via = callApi => M.createConfigApi(() => ({ user: { is_admin: true }, callApi }), { fetch: async () => assert.fail('no fetch') });
  const one = async callApi => { const r = await run(via(callApi), [A]); return [r.done, r.open[0]?.kind]; };
  assert.deepEqual(await one(async () => OK), [1, undefined]);
  assert.deepEqual(await one(async () => '<html>'), [0, 'unclear']);
  assert.deepEqual(await one(async () => { throw { error: 'Request error', status_code: undefined, body: undefined }; }), [0, 'unclear']);
  assert.deepEqual(await one(async () => { throw { status_code: 409, body: { code: 'operation_in_progress' } }; }), [0, 'refused']);
});

// ── 429 ──────────────────────────────────────────────────────────────────

test('429 with 30 seconds: locked up to 29 999 ms, free at 30 000, B is not held up', async () => {
  let now = 1_000_000;
  const clock = () => now;
  const { api, sent } = client((id, n) => (id === A.routerId && n === 1 ? tooEarly() : json(OK)));
  const first = await run(api, [A, B], clock);
  assert.deepEqual([first.done, kinds(first), first.open[0].until], [1, [[A.routerId, 'wait']], 1_030_000]);

  now += 29_999;
  const second = await run(api, M.missingRouters(first), clock);
  assert.deepEqual([second.done, kinds(second)], [0, [[A.routerId, 'wait']]]);
  assert.equal(second.open[0].until, 1_030_000, 'the wait is not started anew');
  assert.deepEqual(sent, [A.routerId, B.routerId]);

  now += 1;
  const third = await run(api, M.missingRouters(second), clock);
  assert.deepEqual([third.done, third.open], [1, []]);
  assert.deepEqual(sent, [A.routerId, B.routerId, A.routerId]);
});

test('the wait of one view counts in the other: both use one client', async () => {
  const { api, sent } = client(() => tooEarly());
  const clock = () => 5_000;
  // "Experte" first, then "Einfach"
  assert.equal((await M.orderBackup(api, A.routerId, undefined, clock)).kind, 'wait');
  assert.deepEqual(kinds(await run(api, [A], clock)), [[A.routerId, 'wait']]);
  // "Einfach" first, then "Experte"
  await run(api, [B], clock);
  assert.equal((await M.orderBackup(api, B.routerId, undefined, clock)).kind, 'wait');
  assert.deepEqual(sent, [A.routerId, B.routerId]);
});

test('another client (another person, another Home Assistant) has its own wait', async () => {
  const one = client(() => tooEarly());
  const two = client(() => json(OK));
  await run(one.api, [A]);
  assert.equal((await run(two.api, [A])).done, 1);
});

for (const [name, headers] of Object.entries({
  'no header': {}, 'an empty one': { 'Retry-After': '' }, 'text': { 'Retry-After': 'bald' }, 'a date': { 'Retry-After': 'Sat, 02 Jan 2027 12:00:00 GMT' },
  'zero': { 'Retry-After': '0' }, 'a negative number': { 'Retry-After': '-5' }, 'hex': { 'Retry-After': '0x1e' }, 'an absurd number': { 'Retry-After': '99999999999' },
})) {
  test(`429 with ${name}: no lock and no made-up time`, async () => {
    const { api } = client(() => tooEarly(headers));
    const r = await run(api, [A], () => 0);
    assert.deepEqual(kinds(r), [[A.routerId, 'refused']]);
    assert.match(r.open[0].message, /Zu früh/);
    assert.doesNotMatch(r.open[0].message, /\d/);
    assert.equal(M.backupLockedUntil(api, A.routerId, 0), null);
  });
}

test('429 over hass.callApi carries no header: no lock, no made-up time', async () => {
  const api = M.createConfigApi(() => ({ user: {}, callApi: async () => { throw { status_code: 429, body: { code: 'rate_limited' } }; } }));
  const r = await run(api, [A], () => 0);
  assert.deepEqual(kinds(r), [[A.routerId, 'refused']]);
  assert.doesNotMatch(r.open[0].message, /\d/);
  assert.equal(M.backupLockedUntil(api, A.routerId, 0), null);
});

test('409 (another backup runs) is no wait, although it carries Retry-After', async () => {
  const { api } = client(() => json({ code: 'operation_in_progress', retryable: true }, 409, { 'Retry-After': '30' }));
  const r = await run(api, [A], () => 0);
  assert.deepEqual(kinds(r), [[A.routerId, 'refused']]);
  assert.equal(M.backupLockedUntil(api, A.routerId, 0), null);
});

test('repeating the missing ones keeps what stays open and adds up', async () => {
  let now = 0;
  let round = 1;
  const { api, sent } = client(id => {
    if (id === A.routerId) return round === 1 ? tooEarly() : json(OK);
    if (id === B.routerId) return json({});
    return json({ ...OK, status: round === 1 ? 'failed' : 'ok' });
  });
  let all = await run(api, [A, B, C], () => now);
  assert.deepEqual(kinds(all), [[A.routerId, 'wait'], [B.routerId, 'unclear'], [C.routerId, 'failed']]);
  round = 2;
  now = 10_000;
  const again = M.missingRouters(all);
  assert.deepEqual(again, [A, C]);
  all = M.mergeRuns(all, again, await run(api, again, () => now));
  assert.deepEqual([all.done, kinds(all)], [1, [[B.routerId, 'unclear'], [A.routerId, 'wait']]]);
  assert.deepEqual(sent, ['rtr_a', 'rtr_b', 'rtr_c', 'rtr_c'], 'A still waits, B is never repeated by itself');
});
