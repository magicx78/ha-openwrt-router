// "Mein Internet geht nicht": wording of every cause, the browser's own test, no answer from Home Assistant.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/help-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './helpModel';", "export * from './helpMock';", "export * from './helpApi';", "export * from './InternetHelp';", "export { TopologyFetchError } from '../api';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = el => renderToStaticMarkup(el).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const causes = () => [...readFileSync(join(here, 'helpModel.ts'), 'utf8').matchAll(/^ {4}case '([a-z_]+)':/gm)].map(m => m[1]);

test('every cause is one sentence with something to do; only "ok" is green', () => {
  assert.equal(causes().length, 19);
  for (const cause of causes()) {
    const answer = M.helpAnswer({ cause, names: ['Flur'] });
    assert.ok(answer.title.endsWith('.'), cause);
    assert.equal(answer.tone === 'ok', cause === 'ok', cause);
    assert.equal(answer.todo.length > 0, cause !== 'no_router', cause);
  }
  assert.equal(M.helpAnswer({ cause: 'something new', names: [] }).tone, 'unknown');
});

test('names of routers are in the sentence', () => {
  assert.match(M.helpAnswer({ cause: 'router_down', names: ['Flur'] }).title, /Der Router „Flur“ antwortet nicht/);
  assert.match(M.helpAnswer({ cause: 'router_down', names: ['Flur', 'Bad'] }).title, /„Flur“, „Bad“/);
  assert.match(M.helpAnswer({ cause: 'weak', names: [] }).todo[0], /näher an einen Router/);
});

test('hints: since when, was gone, mobile data', () => {
  assert.match(M.helpHints(M.mockHelp('provider')).join(' '), /seit \d\d:\d\d Uhr weg.*mobile Daten/);
  assert.match(M.helpHints(M.mockHelp('ok')).join(' '), /Vorhin war das Internet kurz weg/);
  assert.deepEqual(M.helpHints(M.mockHelp('main_down')), []);
});

test('steps say what is not known', () => {
  const view = s => { const v = M.stepView(s); return `${v.tone} ${v.label}: ${v.text}`; };
  assert.equal(view({ id: 'device', state: 'unknown', place: 'unknown', online: null }), 'unknown Dieses Gerät: nicht erkannt');
  assert.equal(view({ id: 'device', state: 'warn', place: 'wifi', router: 'Flur', weak: true, online: true }), 'warn Dieses Gerät: im WLAN von „Flur“, schlechter Empfang');
  // An old place is no current one: the router's poll failed since.
  assert.equal(view({ id: 'device', state: 'unknown', place: 'wifi', router: 'Flur', stale: true, last_signal: -80, weak: false, online: null }),
    'unknown Dieses Gerät: zuletzt im WLAN von „Flur“, Empfang nicht neu gemessen');
  assert.equal(view({ id: 'device', state: 'ok', place: 'wifi', router: null, stale: true, online: true }),
    'ok Dieses Gerät: zuletzt im WLAN, Empfang nicht neu gemessen, kommt ins Internet');
  assert.equal(view({ id: 'wifi', state: 'unknown' }), 'unknown WLAN: nicht prüfbar');
  assert.equal(view({ id: 'internet', state: 'unknown', value: 'unclear' }), 'unknown Internet: nicht prüfbar');
  assert.equal(view({ id: 'router', state: 'warn', down: ['Bad'], total: 3 }), 'warn Router: keine Antwort von „Bad“');
});

test('the browser test: one answer is enough, nothing personal goes out', async () => {
  const seen = [];
  const first = (url, init) => { seen.push([url, init]); return url.startsWith(M.PROBE_URLS[0]) ? Promise.reject(new Error('x')) : Promise.resolve({}); };
  assert.equal(await M.probeInternet(first), true);
  assert.equal(await M.probeInternet(() => Promise.reject(new Error('x'))), false);
  assert.equal(seen.length, 2);
  for (const [, init] of seen) assert.deepEqual([init.credentials, init.referrerPolicy, init.mode], ['omit', 'no-referrer', 'no-cors']);
});

test('the result of the browser goes to the backend', async () => {
  let sent;
  const state = await M.runHelp({ deviceOnline: async () => false, check: async online => { sent = online; return M.mockHelp('device'); } }, () => true);
  assert.equal(sent, false);
  assert.match(state.answer.title, /liegt an diesem Gerät/);
});

test('no answer from Home Assistant: the device speaks for itself; an HTTP error is no network problem', async () => {
  const run = (online, connected, err = new Error('network')) =>
    M.runHelp({ deviceOnline: async () => online, check: () => Promise.reject(err) }, () => connected);
  assert.match((await run(false, false)).answer.title, /mit keinem Netz verbunden/);
  assert.match((await run(true, true)).answer.title, /hat Internet, erreicht aber Home Assistant nicht/);
  assert.match((await run(false, true)).answer.title, /weder das Internet noch Home Assistant/);
  assert.match((await run(true, true, new M.TopologyFetchError('x', null))).answer.title, /erreicht aber Home Assistant nicht/);
  assert.match((await run(true, true, new M.TopologyFetchError('x', 502))).answer.title, /erreicht aber Home Assistant nicht/);
  assert.equal((await run(true, true, new M.TopologyFetchError('x', 500))).kind, 'failed');
});

test('the row is compact until asked', () => {
  const api = M.createMockHelpApi('ok');
  const idle = text(React.createElement(M.InternetHelp, { api }));
  assert.match(idle, /Mein Internet geht nicht/);
  assert.doesNotMatch(idle, /Das wurde geprüft|Schließen/);
  const result = M.mockHelp('main_down');
  const done = text(React.createElement(M.InternetHelp, { api, initial: { kind: 'done', answer: M.helpAnswer(result), result } }));
  assert.match(done, /Der Hauptrouter „Hauptrouter“ antwortet nicht\./);
  assert.match(done, /Noch einmal prüfen/);
});
