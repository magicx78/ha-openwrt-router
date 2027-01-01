// One vocabulary for running actions (actionState.ts) and a limit for reads
// that get no answer (api.withReadLimit) (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/action-state-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './actionState';",
        "export { plainError, isUnconfirmed } from './plainError';",
        "export { ActionNote } from './Controls';",
        "export { TopologyFetchError, withReadLimit, panelRequest, READ_LIMIT_MS } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom', 'react/jsx-runtime'], jsx: 'automatic',
    loader: { '.css': 'empty' },
  });
  M = await import(`${pathToFileURL(outFile).href}?t=${Date.now()}`);
});

const fetchError = (status, detail) => new M.TopologyFetchError(detail ? `HTTP ${status}: ${detail}` : `HTTP ${status}`, status);
const note = state => renderToStaticMarkup(React.createElement(M.ActionNote, { state, onRetry: () => {} }));

test('every phase has a sentence, and none carries a code', () => {
  for (const phase of ['checking', 'waiting', 'running', 'done', 'failed', 'unclear', 'unavailable', 'denied']) {
    assert.ok(M.PHASE_TEXT[phase].length > 5, phase);
    assert.doesNotMatch(M.PHASE_TEXT[phase], /HTTP|\d{3}/);
  }
});

test('a running action is busy, a question and a result are not', () => {
  assert.equal(M.isBusy(M.IDLE), false);
  assert.equal(M.isBusy(M.started('checking')), true);
  assert.equal(M.isBusy(M.started('running')), true);
  assert.equal(M.isBusy(M.started('waiting')), false, 'the person is asked, nothing runs');
  assert.equal(M.isBusy(M.finished()), false);
  assert.equal(M.started('running', 'Sendet …').text, 'Sendet …');
  assert.equal(M.finished('Gespeichert.').text, 'Gespeichert.');
});

test('only a busy action becomes slow', () => {
  assert.equal(M.slowed(M.started('running')).slow, true);
  assert.equal(M.slowed(M.finished()).slow, false, 'the timer fires late: the result stays');
  assert.equal(M.slowed(M.failed(fetchError(500))).slow, false);
  assert.equal(M.slowed(M.IDLE), M.IDLE);
});

test('missing rights and "not there" are told apart from a failure', () => {
  assert.equal(M.failed(fetchError(403)).phase, 'denied');
  assert.equal(M.failed(fetchError(404)).phase, 'unavailable');
  assert.equal(M.failed(fetchError(503)).phase, 'unavailable');
  assert.equal(M.failed(fetchError(500, 'boom')).phase, 'failed');
  assert.equal(M.failed(new TypeError('Failed to fetch')).phase, 'failed');
  const own = M.failed(fetchError(404), 'Das Gerät ist nicht mehr bekannt.');
  assert.equal(own.text, 'Das Gerät ist nicht mehr bekannt.', 'the card may say it in its own words');
  assert.equal(own.error.detail, 'HTTP 404');
});

test('a write without a confirmation is unclear: not failed, no advice to send it again', () => {
  const again = /noch einmal|erneut|try again/i;
  for (const err of [fetchError(504), fetchError(502), new TypeError('Failed to fetch'), new TypeError('Load failed')]) {
    const state = M.writeFailed(err, 'Das Wecksignal ließ sich nicht senden. Versuche es in einer Minute noch einmal.');
    assert.equal(state.phase, 'unclear', String(err));
    assert.match(state.text, /noch keine Bestätigung/);
    assert.match(state.text, /Prüfe zuerst/);
    assert.doesNotMatch(state.text, again, 'the card\'s sentence for a failure is not used');
    assert.equal(M.isBusy(state), false, 'the person may decide to tap again');
    const line = note(state);
    assert.match(line, /role="alert"/);
    assert.doesNotMatch(line, /<button/, 'no "Erneut versuchen"');
    assert.match(line, /<details class="tech-detail">/);
  }
  assert.equal(M.writeFailed(fetchError(504), undefined, 'Prüfe zuerst, ob das Gerät schon aufgewacht ist.').text, 'Prüfe zuerst, ob das Gerät schon aufgewacht ist.');
  // an answer of Home Assistant is a clear end, whatever it says
  assert.equal(M.writeFailed(fetchError(500, 'boom')).phase, 'failed');
  assert.equal(M.writeFailed(fetchError(403)).phase, 'denied');
  assert.equal(M.writeFailed(fetchError(404), 'Nicht mehr bekannt.').text, 'Nicht mehr bekannt.');
  assert.equal(M.writeFailed(fetchError(400)).phase, 'failed');
  // never sent: no connection object at all, or a bug in the panel
  assert.equal(M.writeFailed(new M.TopologyFetchError('Home Assistant not connected', null)).phase, 'failed');
  assert.equal(M.writeFailed(new TypeError('x is not a function')).phase, 'failed');
  // a read that was given up is "too slow", and reading again is right
  assert.equal(M.isUnconfirmed(fetchError(408)), false);
  assert.equal(M.failed(fetchError(504)).phase, 'failed', 'a read or a check may simply be repeated');
});

test('the line on the screen: quiet while it runs, an alert with the technical line when it failed', () => {
  assert.equal(note(M.IDLE), '');
  const running = note(M.started('running'));
  assert.match(running, /role="status"/);
  assert.doesNotMatch(running, /länger als sonst|<button/);
  assert.match(note(M.slowed(M.started('running'))), /länger als sonst/);
  const failed = note(M.failed(fetchError(500, 'boom')));
  assert.match(failed, /role="alert"/);
  assert.match(failed, /Erneut versuchen/);
  assert.match(failed, /<details class="tech-detail">/);
  assert.doesNotMatch(failed.replace(/<details.*<\/details>/, ''), /HTTP|boom/);
  assert.doesNotMatch(note(M.failed(fetchError(403))), /Erneut versuchen/, 'trying again does not bring rights');
});

test('a read without an answer is given up with a plain sentence', async () => {
  let aborted = false;
  const never = signal => new Promise(() => { signal.addEventListener('abort', () => { aborted = true; }); });
  await assert.rejects(M.withReadLimit(never, 20), err => {
    assert.ok(err instanceof M.TopologyFetchError);
    assert.equal(err.status, 408);
    assert.equal(err.code, 'timeout');
    const plain = M.plainError(err);
    assert.equal(plain.kind, 'slow');
    assert.match(plain.text, /braucht zu lange/);
    return true;
  });
  assert.equal(aborted, true, 'the request itself is ended');
  assert.equal(await M.withReadLimit(async () => 7, 20), 7);
  await assert.rejects(M.withReadLimit(async () => { throw fetchError(500); }, 20), /HTTP 500/);
  assert.ok(M.READ_LIMIT_MS >= 60_000, 'longer than a proxy in front of Home Assistant waits');
});

test('reads get the limit, actions that write never do', async () => {
  const seen = [];
  const before = globalThis.window;
  globalThis.window = { fetch: async (url, init) => { seen.push([init.method, init.signal instanceof AbortSignal]); return { ok: true, json: async () => ({}) }; } };
  try {
    const hass = () => ({ auth: { data: { access_token: 't' } }, callApi: async () => ({}) });
    await M.panelRequest(hass, 'GET', 'x');
    await M.panelRequest(hass, 'POST', 'x', {});
  } finally {
    globalThis.window = before;
  }
  assert.deepEqual(seen, [['GET', true], ['POST', false]]);
});

test('cards that moved use the shared state, not a flag of their own', () => {
  for (const file of ['../records/WakeButton.tsx', '../emergency/SheetCard.tsx']) {
    const src = readFileSync(join(here, file), 'utf8');
    assert.match(src, /useActionState\(\)/, file);
    assert.doesNotMatch(src, /setBusy/, file);
  }
});
