// Emergency sheet: order of the devices, what is on the paper, and the card (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/sheet-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './sheetModel';", "export * from './sheetMock';", "export * from './sheetPrint';", "export * from './SheetCard';", "export * from './SheetPaper';", "export { MOCK_DATA } from '../mockData';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
    plugins: [{
      name: 'inline-css',
      setup(b) {
        b.onResolve({ filter: /\.css\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace('?inline', '')), namespace: 'css' }));
        b.onLoad({ filter: /.*/, namespace: 'css' }, async a => ({ contents: (await import('node:fs')).readFileSync(a.path, 'utf8'), loader: 'text' }));
      },
    }],
  });
  M = await import(pathToFileURL(outFile).href);
});

const paper = (scenario, topology = M.MOCK_DATA) => renderToStaticMarkup(React.createElement(M.SheetPaper, {
  devices: M.sheetDevices(topology), data: M.mockSheet(scenario), now: new Date(2026, 11, 28) }));
const text = html => html.replace(/<[^>]+>/g, '').replace(/\s+/g, ' ');
const cardHtml = (scenario, more = {}) => renderToStaticMarkup(React.createElement(M.SheetCard, {
  api: M.createMockSheetApi(scenario, true), topology: M.MOCK_DATA, initial: M.mockSheet(scenario), inApp: false, ...more }));
const card = (...args) => text(cardHtml(...args));
const ap = (id, uplinkTo) => ({ id, name: id, model: '', ip: '', uplinkTo });
const home = (accessPoints, switchNodes = []) => ({ gateway: { id: 'gw', name: 'gw', model: '', ip: '' }, accessPoints, switchNodes });

test('every device comes after the one it hangs on, the main router first', () => {
  const list = M.sheetDevices(M.MOCK_DATA);
  assert.equal(list.length, 2 + M.MOCK_DATA.accessPoints.length);
  assert.ok(list[0].main && list[0].after === null);
  list.slice(1).forEach((d, i) => assert.ok(list.slice(0, i + 1).some(p => p.name === d.after), d.name));
});

test('a loop, an unknown parent or a guessed switch loses no device', () => {
  const order = M.sheetDevices(home([ap('a', 'b'), ap('b', 'a'), ap('c', 'gone'), ap('d', 'guess'), ap('e', 'd')], [{ id: 'guess', label: 'Switch?' }]));
  assert.deepEqual(order.map(d => d.name).sort(), ['a', 'b', 'c', 'd', 'e', 'gw']);
  assert.equal(order.find(d => d.name === 'd').after, 'gw');
  assert.equal(order.find(d => d.name === 'e').after, 'd');
  assert.deepEqual(M.sheetDevices({ noRouters: true }), []);
});

test('the modem goes in before the main router; without a modem nobody looks for one', () => {
  const html = text(paper('filled'));
  assert.ok(html.indexOf('Zuerst das Modem') < html.indexOf('Dann den Hauptrouter') && html.includes('Zuerst das Modem'));
  assert.match(html, /Flur, kleiner weißer Kasten/);
  assert.doesNotMatch(text(paper('nomodem')), /Modem/);
});

test('a single router: no advice about other routers', () => {
  const html = text(paper('filled', home([])));
  assert.doesNotMatch(html, /Raum betroffen|anderen Geräte/);
});

test('entered place, else the room of Home Assistant, else a blank', () => {
  assert.match(text(paper('filled')), /Dachboden/);
  assert.match(text(paper('empty')), /Flur/);
  assert.equal(M.missingText(M.sheetDevices(M.MOCK_DATA), M.mockSheet('filled')), '');
  assert.match(M.missingText(M.sheetDevices(M.MOCK_DATA), M.mockSheet('empty')), /Ort von 9 Geräten, Ort des Modems, Telefon des Anbieters/);
});

test('password and customer number are blanks, whatever is stored', () => {
  assert.match(paper('filled'), /WLAN-Passwort: <span class="nsheet-blank"/);
  assert.match(paper('filled'), /Kundennummer<\/th><td><span class="nsheet-blank/);
});

test('the file needs nothing from outside and escapes names', () => {
  const evil = home([{ ...ap('x', 'gw'), name: '<img src=x>' }]);
  const file = M.sheetFile(paper('filled', evil));
  assert.doesNotMatch(file, /<img|<script|https?:|url\(/);
  assert.match(file, /\.nsheet \{/);
});

test('in the app there is no dead print button', () => {
  assert.match(cardHtml('filled'), />Drucken<\/button>/);
  assert.doesNotMatch(cardHtml('filled', { inApp: true }), />Drucken<\/button>/);
  assert.match(card('filled', { inApp: true }), /kann nicht selbst drucken/);
  assert.ok(M.isHomeAssistantApp('Home Assistant/2026.12 (Android 15) Mozilla/5.0'));
  assert.ok(!M.isHomeAssistantApp('Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) Safari/604.1'));
});

test('only administrators can enter something', () => {
  assert.match(card('empty'), /Angaben eintragen/);
  const user = { ...M.mockSheet('empty'), can_edit: false };
  assert.doesNotMatch(card('empty', { initial: user }), /Angaben eintragen/);
});
