// A list that loads again and again: one request at a time, the newest answer
// stays, a card that closes ends its read (latestRead.ts, readLimit.ts) (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/latest-read-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './latestRead';",
        "export * from './readLimit';",
        "export { TopologyFetchError, apiRequest, withReadLimit } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom', 'react/jsx-runtime'], jsx: 'automatic',
    loader: { '.css': 'empty' },
  });
  M = await import(`${pathToFileURL(outFile).href}?t=${Date.now()}`);
});

const tick = () => new Promise(resolve => setTimeout(resolve, 0));

/** A source of answers the test sends by hand; it knows how many requests are open. */
function source() {
  const calls = [];
  const read = signal => new Promise((resolve, reject) => {
    const call = { signal, resolve, reject, over: false };
    signal.addEventListener('abort', () => { call.over = true; });
    calls.push(call);
  });
  const open = () => calls.filter(c => !c.over).length;
  const send = (index, value) => { calls[index].over = true; calls[index].resolve(value); return tick(); };
  const fail = (index, err) => { calls[index].over = true; calls[index].reject(err); return tick(); };
  return { calls, read, open, send, fail };
}

function reader(src) {
  const told = [];
  const of = new M.LatestRead(src.read, state => told.push(state));
  return { of, told, last: () => told.at(-1) };
}

test('an older answer never replaces a newer one: the wish waits for the open request', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  of.ask('t2');
  of.ask('t3');
  assert.equal(src.calls.length, 1, 'two wishes while a request is open send nothing');
  assert.equal(last().loading, true);
  await src.send(0, 'old');
  assert.equal(src.calls.length, 2, 'the wishes are one request, asked after the open one');
  assert.equal(last().data, 'old');
  assert.equal(last().loading, true, 'the newer list is on its way');
  await src.send(1, 'new');
  assert.deepEqual(last(), { data: 'new', error: null, loading: false });
  assert.equal(src.calls.length, 2, 'nothing more without a new wish');
});

test('the same snapshot asks once', async () => {
  const src = source();
  const { of } = reader(src);
  of.show('t1');
  of.ask('t1');
  await src.send(0, 'a');
  of.ask('t1');
  assert.equal(src.calls.length, 1);
  of.ask('t2');
  assert.equal(src.calls.length, 2);
});

test('an error keeps the last list and is gone with the next answer', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  await src.send(0, 'list');
  of.ask('t2');
  const boom = new Error('boom');
  await src.fail(1, boom);
  assert.deepEqual(last(), { data: 'list', error: boom, loading: false });
  of.ask('t3');
  await src.send(2, 'next');
  assert.deepEqual(last(), { data: 'next', error: null, loading: false });
});

test('a late error of a request that was given up changes nothing', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  of.restart();
  assert.equal(src.calls[0].signal.aborted, true, 'the first request is ended');
  assert.equal(src.open(), 1);
  await src.send(1, 'fresh');
  await src.fail(0, new Error('late'));
  await src.send(0, 'stale');
  assert.deepEqual(last(), { data: 'fresh', error: null, loading: false });
});

test('"Erneut versuchen" asks at once, also while a request without an answer is open', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  await src.fail(0, new Error('timeout'));
  assert.equal(last().data, null);
  assert.ok(last().error);
  of.restart();
  assert.equal(src.calls.length, 2);
  of.restart();
  assert.equal(src.calls.length, 3);
  assert.equal(src.open(), 1, 'the one before is ended');
  await src.send(2, 'list');
  assert.deepEqual(last(), { data: 'list', error: null, loading: false });
});

test('a closed card ends its read, drops the answer and asks nothing new', async () => {
  const src = source();
  const { of, told } = reader(src);
  of.show('t1');
  of.ask('t2');
  of.close();
  assert.equal(src.calls[0].signal.aborted, true);
  assert.equal(src.open(), 0);
  const before = told.length;
  await src.send(0, 'late');
  of.ask('t3');
  of.restart();
  assert.equal(told.length, before, 'no state for a card that is gone');
  assert.equal(src.calls.length, 1, 'and no request');
});

test('shown again after closing (React mounts twice while developing): one open request, its answer counts', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  of.close();
  of.show('t1');
  assert.equal(src.calls.length, 2);
  assert.equal(src.open(), 1);
  await src.send(1, 'list');
  assert.equal(last().data, 'list');
});

test('a write on its way: the older answer is given up, one new request when the write is over', async () => {
  const src = source();
  const { of, last } = reader(src);
  of.show('t1');
  await src.send(0, 'on');
  of.ask('t2');
  const release = of.hold();
  assert.equal(src.calls[1].signal.aborted, true, 'asked before the write, so it is out of date');
  // wishes and retries during the write wait for its end
  of.ask('t3');
  of.ask('t4');
  of.restart();
  assert.equal(src.calls.length, 2, 'no request beside the write');
  await src.send(1, 'on (before the write)');
  assert.equal(last().data, 'on');
  const told = last();
  await src.fail(1, new Error('late'));
  assert.equal(last(), told, 'a late error says nothing either');
  release();
  release();
  assert.equal(src.calls.length, 3, 'one request for everything that waited, also when released twice');
  await src.send(2, 'off');
  assert.deepEqual(last(), { data: 'off', error: null, loading: false });
});

test('a write while nothing is open asks nothing by itself', async () => {
  const src = source();
  const { of } = reader(src);
  of.show('t1');
  await src.send(0, 'on');
  of.hold()();
  assert.equal(src.calls.length, 1);
  of.ask('t2');
  assert.equal(src.calls.length, 2, 'and the next wish is asked as always');
});

test('two writes at once: the request waits for the last one', () => {
  const src = source();
  const { of } = reader(src);
  of.show('t1');
  const [first, second] = [of.hold(), of.hold()];
  first();
  first();
  assert.equal(src.calls.length, 1, 'the second write is still on its way');
  second();
  assert.equal(src.calls.length, 2);
});

test('closed during a write: no request afterwards; shown again it waits for the write', () => {
  const src = source();
  const { of } = reader(src);
  of.show('t1');
  const gone = of.hold();
  of.close();
  gone();
  assert.equal(src.calls.length, 1, 'a card that is gone asks nothing');
  const write = of.hold();
  of.show('t2');
  assert.equal(src.calls.length, 1);
  write();
  assert.equal(src.calls.length, 2);
});

test('read order: an answer counts only when nothing newer is shown and no write has ended since', () => {
  const order = new M.ReadOrder();
  const [a, b] = [order.ask(), order.ask()];
  assert.equal(a.overtaken(), false);
  assert.equal(b.take(), true);
  assert.equal(a.overtaken(), true, 'its error says nothing any more');
  assert.equal(a.take(), false);
  // asked before the write, answered after it
  const before = order.ask();
  order.written();
  assert.equal(before.overtaken(), true);
  assert.equal(before.take(), false);
  const after = order.ask();
  assert.equal(after.overtaken(), false);
  assert.equal(after.take(), true);
  // in the order they were asked, every answer counts
  const [c, d] = [order.ask(), order.ask()];
  assert.deepEqual([c.take(), d.take()], [true, true]);
});

test('a read that throws at once is an error, not a crash', async () => {
  const told = [];
  const of = new M.LatestRead(() => { throw new Error('no client'); }, s => told.push(s));
  of.show('t1');
  await tick();
  assert.match(String(told.at(-1).error), /no client/);
  assert.equal(told.at(-1).loading, false);
});

test('the limit: an answer just in time counts, a later one is dropped, the caller can end the read', async () => {
  const late = () => new Error('too late');
  const after = (ms, value) => () => new Promise(resolve => setTimeout(() => resolve(value), ms));
  assert.equal(await M.limitRead(after(5, 'in time'), late, 60), 'in time');
  await assert.rejects(M.limitRead(after(120, 'late'), late, 30), /too late/);
  // the caller's own signal ends the fetch
  const stop = new AbortController();
  let seen;
  const pending = M.limitRead(signal => new Promise((_, reject) => {
    seen = signal;
    signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' })));
  }), late, 1_000, stop.signal);
  stop.abort();
  await assert.rejects(pending, { name: 'AbortError' });
  assert.equal(seen.aborted, true);
  // a signal that is over already: nothing is waited for
  let gone;
  await assert.rejects(M.limitRead(signal => { gone = signal.aborted; return Promise.reject(new Error('x')); }, late, 1_000, stop.signal));
  assert.equal(gone, true);
});

test('apiRequest hands the caller\'s signal to a read and never to a write', async () => {
  const hass = { auth: { data: { access_token: 't' } }, callApi: async () => { throw new Error('callApi not expected'); } };
  const seen = [];
  const realWindow = globalThis.window;
  globalThis.window = { fetch: (url, init) => {
    seen.push(init);
    if (init.method === 'POST') return Promise.resolve(new Response('{}', { status: 200 }));
    return new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' }))));
  } };
  try {
    const stop = new AbortController();
    const read = M.apiRequest(() => hass, 'GET', 'openwrt_router/devices', undefined, stop.signal);
    await tick();
    stop.abort();
    await assert.rejects(read, { name: 'AbortError' });
    assert.equal(seen[0].signal.aborted, true);
    await M.apiRequest(() => hass, 'POST', 'openwrt_router/devices/wake', { mac: 'x' }, stop.signal);
    assert.equal(seen[1].signal, undefined, 'a write is not ended by the panel');
  } finally {
    globalThis.window = realWindow;
  }
});
