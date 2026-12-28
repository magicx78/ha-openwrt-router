// The list of changes: wording and the card (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/changes-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './changeText';", "export * from './changeMock';", "export * from './changeApi';", "export * from './ChangesCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const card = (rows, expert = false) => renderToStaticMarkup(React.createElement(M.ChangesCard, { api: M.createMockChangeApi(), initial: rows, expert }));
const row = more => M.mockChange('x', more);

test('every kind has a sentence, also one nobody has told the panel about', () => {
  for (const kind of ['wifi', 'service', 'tunnel', 'ddns', 'port', 'internet']) {
    const off = M.changeTitle(row({ kind }));
    assert.notEqual(off, M.changeTitle(row({ kind, before: false, after: true })));
    assert.doesNotMatch(off, /undefined|\?/);
  }
  assert.match(M.changeTitle(row({ kind: 'wifi.channel', before: 1, after: 11 })), /von 1 auf 11/);
  const other = { kind: 'new.kind', name: 'Drucker' };
  assert.match(M.changeTitle(row({ ...other, before: null, after: {} })), /angelegt/);
  assert.match(M.changeTitle(row({ ...other, before: {}, after: null })), /gelöscht/);
  assert.match(M.changeTitle(row({ ...other, before: {}, after: {} })), /geändert/);
  assert.match(M.changeTitle(row({ ...other, name: '' })), /Einstellung am Router/);
});

test('the firewall: what was asked, and no fingerprint', () => {
  const rule = more => row({ kind: 'firewall.rule', name: 'Gäste ins Heimnetz sperren', before: 'sha256:0', after: 'sha256:1', ...more });
  assert.equal(M.changeTitle(rule()), 'Firewall: Gäste ins Heimnetz sperren');
  assert.match(M.changeTitle(rule({ detail: { undo: true } })), /^Firewall zurückgestellt/);
  assert.equal(M.beforeText(rule()), '');
  assert.match(M.undoQuestion(rule()), /Regeln von davor/);
  assert.match(M.statusText(rule({ status: 'final' })), /nicht vollständig gelesen/);
});

test('a row without a button says why', () => {
  for (const status of ['back', 'superseded', 'changed', 'offline', 'unknown', 'final']) assert.ok(M.statusText(row({ status })), status);
  assert.equal(M.statusText(row({})), '');
  assert.match(M.statusText(row({ status: 'back', undone_at: 1 })), /Zurückgenommen um/);
  assert.match(M.statusText(row({ status: 'back', ok: false })), /nicht geklappt/);
  assert.match(M.statusText(row({ status: 'final', kind: 'wifi.password' })), /alte Passwort nicht gespeichert/);
});

test('the question names the price', () => {
  assert.match(M.undoQuestion(row({ kind: 'port' })), /aus dem Internet erreichbar/);
  assert.match(M.undoQuestion(row({ kind: 'tunnel', before: false, after: true })), /vielleicht auch du/);
  assert.match(M.undoQuestion(row({ before: false, after: true })), /verlieren die Verbindung/);
  assert.match(M.undoQuestion(row({ kind: 'dhcp.fixed', name: 'Drucker', before: null, after: {} })), /wieder gelöscht/);
});

test('"Einfach" shows five rows without routine and without technical values', () => {
  const html = card(M.mockChanges());
  assert.equal((html.match(/class="change-row"/g) ?? []).length, 5);
  assert.match(html, /Alle 8 Änderungen anzeigen/);
  assert.doesNotMatch(html, /Nachtruhe,|automatische Kanalwahl|ref_a|Technische/);
});

test('"Experte" has everything with its technical values', () => {
  const html = card(M.mockChanges(), true);
  assert.equal((html.match(/class="change-row"/g) ?? []).length, 8);
  assert.match(html, /ref_a/);
  assert.match(html, /Auch Nachtruhe/);
  assert.match(html, /Alle Router/);
});

test('a change taken back can be put in again at the same row', async () => {
  const api = M.createMockChangeApi();
  const rows = await api.undo('a', false);
  assert.equal(M.simpleRows(rows).filter(r => r.id.startsWith('a')).length, 1);
  const html = card(rows);
  assert.match(html, /Zurückgenommen um/);
  assert.match(html, /Doch wieder so/);
});

test('days have names', () => {
  const now = new Date(2026, 11, 28, 0, 30).getTime();
  assert.equal(M.dayText(now / 1000 - 60, now), 'Heute');
  assert.equal(M.dayText(now / 1000 - 3600, now), 'Gestern');
  assert.match(M.dayText(now / 1000 - 3 * 86400, now), /25\. Dezember/);
});

test('empty list, client and error texts', async () => {
  assert.match(card([]), /Noch keine Änderungen/);
  const calls = [];
  const api = M.createChangeApi(() => ({ callApi: async (...a) => { calls.push(a); return { changes: [] }; } }));
  await api.load();
  await api.undo('x', true);
  assert.deepEqual(calls.map(c => c.slice(0, 3)), [
    ['GET', 'openwrt_router/changes', undefined], ['POST', 'openwrt_router/changes/undo', { id: 'x', confirmed: true }],
  ]);
  assert.match(M.changeErrorText(new Error('x')), /nicht geklappt/);
});
