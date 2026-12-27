// Router tests in "Einfach": wording, order, who sees the card, what is sent.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/links-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './linksModel';", "export * from './linksMock';", "export { createLinksApi } from './linksApi';", "export { LinksCard } from './LinksCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const card = (scenario, admin = true) => renderToStaticMarkup(
  React.createElement(M.LinksCard, { api: M.createMockLinksApi(scenario, admin), initial: M.mockLinks(scenario, admin) }),
).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

const router = (verdict, link = 'network', reason = null) => ({ router_id: 'r', name: 'Flur', test: { verdict, link, reason } });

test('only a measured good link is good; every problem comes with advice', () => {
  for (const link of ['network', 'provider']) {
    for (const verdict of ['good', 'lossy', 'slow', 'down', 'silent', 'waiting', 'unknown', 'something new', undefined]) {
      const view = M.linkView(router(verdict, link));
      assert.equal(view.tone === 'ok', verdict === 'good', `${verdict}`);
      assert.equal(view.advice !== null, ['lossy', 'slow', 'down'].includes(verdict), `${verdict}`);
    }
  }
});

test('every reason of the backend has a text', () => {
  const py = ['diag_router_tests.py', 'api.py'].map(f => readFileSync(join(here, '../../../..', f), 'utf8')).join('\n');
  const codes = [...py.matchAll(/^(?:SKIP|DIAG_PING_REASON)_[A-Z_]+(?:: Final)? = "([a-z_]+)"/gm)].map(m => m[1]);
  assert.ok(codes.length >= 10, codes.join());
  for (const code of codes) {
    assert.ok(M.TEST_REASON_TEXT[code], code);
    assert.ok(M.linkView(router('unknown', 'network', code)).text.includes(M.TEST_REASON_TEXT[code]));
  }
});

test('problems first, and the headline names the place', () => {
  const stuck = M.mockLinks('stuck').routers;
  assert.deepEqual(M.sortedLinks(stuck).map(r => r.name), ['Garten', 'Werkstatt', 'Hauptrouter', 'Keller', 'Flur']);
  assert.deepEqual(M.linksHead(stuck), { tone: 'bad', title: 'Es klemmt bei 2 Routern' });
  assert.equal(M.linksHead([router('lossy')]).title, 'Es klemmt bei „Flur“');
  assert.equal(M.linksHead(M.mockLinks('good').routers).title, 'Alle Verbindungen sind gut');
  assert.equal(M.linksHead([router('good'), router('silent')]).title, '1 von 2 Verbindungen geprüft, alle gut');
  assert.equal(M.linksHead([]).tone, 'unknown');
  assert.equal(M.linksHead([router('waiting')]).tone, 'unknown');
});

test('off: an administrator gets the switch, everyone else no card', () => {
  assert.match(card('off'), /Prüfung einschalten/);
  assert.match(card('off'), /auf den Routern wird nichts verändert/);
  assert.equal(card('off', false), '');
});

test('on: advice for everyone, the switch for administrators only', () => {
  assert.match(card('stuck', false), /Was du tun kannst: Prüfe, ob der nächste Router Strom hat/);
  assert.doesNotMatch(card('stuck', false), /ausschalten/);
  assert.match(card('stuck'), /Prüfung ausschalten/);
  assert.doesNotMatch(card('stuck'), /rtr_/);
});

test('intervals in words', () => {
  assert.equal(M.everyText(900), 'alle 15 Minuten');
  assert.equal(M.everyText(3600), 'jede Stunde');
  assert.equal(M.everyText(5400), 'alle 90 Minuten');
  assert.equal(M.everyText(21600), 'alle 6 Stunden');
});

test('one read route; on also starts the diagnosis, off stops only the tests', async () => {
  const calls = [];
  const api = M.createLinksApi(() => ({ callApi: (...a) => { calls.push(a); return Promise.resolve({}); } }));
  await api.load();
  await api.switchTests(true);
  await api.switchTests(false);
  assert.deepEqual(calls.map(c => c.slice(0, 3).filter(x => x !== undefined)), [
    ['GET', 'openwrt_topology/diagnostics/links'],
    ['POST', 'openwrt_topology/diagnostics/settings', { enabled: true, router_tests: true }],
    ['POST', 'openwrt_topology/diagnostics/settings', { router_tests: false }],
  ]);
});
