// Internet usage: wording and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/usage-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './usageModel';",
        "export * from './usageMock';",
        "export { createUsageApi } from './usageApi';",
        "export { UsageCard } from './UsageCard';",
        "export { UsageExpert } from './UsageExpert';",
        "export { PanelRoot } from '../simple/PanelRoot';",
        "export { MOCK_DATA } from '../mockData';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const render = (view, data, admin = true) =>
  text(renderToStaticMarkup(React.createElement(M[view], { api: M.createMockUsageApi(admin), initial: data })));

test('only a real comparison is called usual', () => {
  assert.deepEqual(['usual', 'more', 'upload', 'learning', 'unknown'].map(s => M.usageHead(M.SCENARIOS[s]).tone),
    ['ok', 'warn', 'warn', 'unknown', 'unknown']);
  assert.match(M.usageHead(M.SCENARIOS.learning).sub, /5 ganz gemessene Tage, bisher sind es 2/);
  assert.doesNotMatch(render('UsageCard', M.SCENARIOS.unknown), /0 B|NaN|undefined|null/);
});

test('more than usual says how much, why that happens and when to act', () => {
  const card = render('UsageCard', M.SCENARIOS.more);
  assert.match(card, /Heute wurde deutlich mehr geladen als sonst/);
  assert.match(card, /91,0 GB geladen, an einem üblichen Tag sind es etwa 21,5 GB/);
  assert.match(card, /Du musst nur etwas tun, wenn/);
  assert.match(card, /Laptop Test 78,5 GB ! lädt mehr als sonst/);
  assert.match(M.usageHead(M.SCENARIOS.upload).title, /mehr gesendet als sonst um diese Uhrzeit/);
});

test('the cause is only ever probable', () => {
  assert.equal(M.causeText(M.USUAL), 'Wahrscheinlich lädt gerade: Fernseher Wohnzimmer.');
  assert.match(M.causeText(M.SCENARIOS.upload), /^Vermutlich sendet ein Gerät am Kabel/);
  assert.equal(M.causeText(M.SCENARIOS.learning), '');
  assert.equal(M.causeText(M.SCENARIOS.off), '');
});

test('rates are put into a picture', () => {
  assert.equal(M.rateMeaning(2e6), 'weniger als ein Film in HD');
  assert.equal(M.rateMeaning(5e6), 'etwa so viel wie ein Film in HD');
  assert.equal(M.rateMeaning(26e6), 'etwa so viel wie 5 Filme in HD gleichzeitig');
  assert.match(M.nowText(M.SCENARIOS.learning), /fast nichts los/);
  assert.equal(M.nowText(M.SCENARIOS.unknown), 'Nicht gemessen.');
});

test('bars: gaps are not zero, a part of a day is marked', () => {
  const { bars, usual } = M.dayBars(M.USUAL);
  assert.equal(bars.length, 8);
  assert.equal(bars.at(-1).label, 'heute');
  assert.ok(usual > 0 && usual <= 100);
  assert.match(bars.find(b => !b.complete).spoken, /nur teilweise gemessen/);
  const young = M.dayBars(M.SCENARIOS.learning);
  assert.equal(young.usual, null);
  assert.equal(young.bars[0].value, '–');
  assert.match(young.bars[0].spoken, /nicht gemessen/);
  assert.equal(young.bars.at(-1).value, '<1');
});

test('names as in the rest of the panel, a forgotten device says so', () => {
  const names = M.USUAL.devices.rows.map(M.usageDeviceName);
  assert.equal(names[5], 'radio-test');
  assert.equal(names[6], 'Privat-MAC …0a:07');
  assert.equal(M.usageDeviceName({ ...M.USUAL.devices.rows[0], mac: null }), 'Nicht mehr bekanntes Gerät');
});

test('switching on is offered to administrators only', () => {
  assert.match(render('UsageCard', M.SCENARIOS.off), /Verbrauch je Gerät messen/);
  const other = render('UsageCard', M.SCENARIOS.off, false);
  assert.doesNotMatch(other, /Verbrauch je Gerät messen/);
  assert.match(other, /Ein Administrator kann es hier einschalten/);
  assert.match(render('UsageCard', M.SCENARIOS.learning), /5 von 7 Routern\. .*An allen Routern messen/);
  assert.doesNotMatch(render('UsageCard', M.USUAL), /messen lassen|An allen Routern/);
});

test('an unusual device is shown even behind "Alle anzeigen"', () => {
  const rows = M.USUAL.devices.rows.map((d, i) => (i === 5 ? { ...d, unusual: ['up'] } : d));
  const card = render('UsageCard', { ...M.USUAL, devices: { ...M.USUAL.devices, rows } });
  assert.match(card, /radio-test/);
  assert.doesNotMatch(card, /Privat-MAC/); // almost nothing used
});

test('expert: the same answer with the figures behind it', () => {
  for (const [name, data] of Object.entries(M.SCENARIOS)) {
    const html = render('UsageExpert', data);
    assert.ok(html.includes(M.usageHead(data).title), name);
    assert.doesNotMatch(html, /NaN|undefined/, name);
  }
  const html = render('UsageExpert', M.USUAL);
  assert.match(html, /Median 21,5 GB, höchster Tag 34,0 GB, Schwelle 34,0 GB, 10 Tage/);
  assert.match(html, /02:00:00:00:0A:07/);
});

test('the card is part of "Einfach" when there is a client', () => {
  const root = usage => text(renderToStaticMarkup(React.createElement(M.PanelRoot, { data: M.MOCK_DATA, isAdmin: false, usage })));
  assert.match(root(M.createMockUsageApi(false)), /Internet-Nutzung Wird geladen/);
  assert.doesNotMatch(root(undefined), /Internet-Nutzung Wird geladen/);
});

test('the client asks the two routes', async () => {
  const calls = [];
  const hass = { user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return M.USUAL; } };
  const api = M.createUsageApi(() => hass);
  await api.load();
  await api.enable();
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [['GET', 'openwrt_router/usage'], ['POST', 'openwrt_router/usage/enable']]);
});

test('the table of days starts with the first measured day', () => {
  const day = (date, measured_s) => ({ date, measured_s, down: null, up: null, complete: false });
  const dates = days => M.measuredDays(days).map(d => d.date);
  assert.deepEqual(dates([day('1', 0), day('2', 60), day('3', 0), day('4', 9)]), ['2', '3', '4']);
  assert.deepEqual(dates([day('1', 0), day('2', 0)]), ['2'], 'today stays');
  assert.deepEqual(dates([]), []);
});
