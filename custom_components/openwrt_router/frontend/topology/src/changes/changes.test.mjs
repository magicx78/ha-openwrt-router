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

test('a port forward says what happened and what taking it back opens or closes', () => {
  const rule = (before, after) => row({ kind: 'port.rule', name: 'Haus', before, after });
  assert.equal(M.changeTitle(rule(null, {})), 'Portfreigabe „Haus“ angelegt');
  assert.equal(M.changeTitle(rule({}, null)), 'Portfreigabe „Haus“ gelöscht');
  assert.equal(M.changeTitle(rule({}, {})), 'Portfreigabe „Haus“ geändert');
  assert.match(M.undoQuestion(rule(null, {})), /wieder gelöscht/);
  assert.match(M.undoQuestion(rule({}, null)), /aus dem Internet erreichbar/);
  assert.match(M.undoQuestion(rule({}, {})), /alten Ports/);
});

test('open lists hear when something was taken back, also when it failed', async () => {
  let heard = 0;
  const quiet = M.onUndone(() => { heard += 1; });
  const api = M.createChangeApi(() => null);
  await api.undo('x', true).catch(() => {});
  quiet();
  await api.undo('x', true).catch(() => {});
  assert.equal(heard, 1);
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
  assert.match(M.undoQuestion(row({ kind: 'new.kind', name: 'Drucker', before: null, after: {} })), /wieder gelöscht/);
});

test('"Einfach" shows five rows without routine and without technical values', () => {
  const html = card(M.mockChanges());
  assert.equal((html.match(/class="change-row"/g) ?? []).length, 5);
  assert.match(html, /Alle 9 Änderungen anzeigen/);
  assert.doesNotMatch(html, /Nachtruhe,|automatische Kanalwahl|ref_a|Technische/);
});

test('"Experte" has everything with its technical values', () => {
  const html = card(M.mockChanges(), true);
  assert.equal((html.match(/class="change-row"/g) ?? []).length, 9);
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

test('addresses: a fixed one, a new one, none any more, and the range', () => {
  const fixed = (before, after) => row({ kind: 'dhcp.fixed', name: 'Drucker', before, after });
  const first = fixed(null, { mac: 'x', ip: '192.0.2.60' });
  assert.equal(M.changeTitle(first), '„Drucker“ bekommt immer die Adresse 192.0.2.60');
  assert.equal(M.beforeText(first), 'keine feste Adresse');
  assert.match(M.undoQuestion(first), /kann sich danach wieder ändern/);
  const moved = fixed({ ip: '192.0.2.60' }, { ip: '192.0.2.61' });
  assert.match(M.changeTitle(moved), /geändert: 192\.0\.2\.61/);
  assert.equal(M.beforeText(moved), '192.0.2.60');
  assert.match(M.changeTitle(fixed({ ip: '192.0.2.60' }, null)), /keine feste Adresse mehr/);
  const range = (before, after) => row({ kind: 'dhcp.range', name: 'lan', before, after });
  assert.match(M.changeTitle(range({ start: '100' }, { start: '50' })), /Adressvergabe im Netz „lan“ geändert/);
  assert.match(M.changeTitle(range({ start: '100' }, { start: '100', ignore: '1' })), /verteilt keine Adressen mehr/);
  assert.equal(M.beforeText(range({ start: '100' }, { start: '100', ignore: '1' })), 'an');
});

test('the buttons stand at the change, not also at its way back', () => {
  const rows = [row({ id: 'u', before: false, after: true, undo_of: 'x' }), row({ status: 'back', undone_at: 1, redo: 'u' })];
  const html = card(rows, true);
  assert.equal(html.split('aria-label="Rückgängig').length, 1);
  assert.equal(html.split('aria-label="Doch wieder so').length, 2);
  // the change itself is no longer in the list
  assert.match(card([rows[0]], true), /aria-label="Rückgängig/);
});
