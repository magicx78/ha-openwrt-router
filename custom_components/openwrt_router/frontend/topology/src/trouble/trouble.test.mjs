// Devices that keep dropping out: wording, guess against measured, who sees the card.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/trouble-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './troubleModel';", "export * from './troubleMock';", "export { TroubleCard, TroubleSection } from './TroubleCard';", "export { createIntelApi } from '../api';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const html = (what, data) => renderToStaticMarkup(
  React.createElement(M[what], { api: M.createMockTroubleApi('ok'), initial: data, onOpen: () => {} }),
);
const show = (what, scenario) => html(what, M.mockTrouble(scenario)).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('the simple card names device, count, reason and advice, without jargon', () => {
  const text = show('TroubleCard', 'hints');
  assert.match(text, /6 Geräte fliegen immer wieder raus/);
  assert.match(text, /In 7 Tagen 41-mal rausgeflogen, verteilt auf 7 Tage/);
  assert.match(text, /Was du tun kannst: Das Gerät oder den Router etwas umstellen/);
  assert.match(text, /Gartenkamera, Waage/);
  assert.doesNotMatch(text, /dBm|DHCP|Roaming|Reconnect|undefined|null/);
});

test('only what a router log says is a reason, the rest is a guess', () => {
  const words = { measured: 'Grund:', guess: 'Vermutung:', unknown: 'Grund unbekannt:' };
  for (const d of M.mockTrouble('hints').devices) assert.equal(M.certaintyLabel(d), words[d.certainty]);
});

test('every reason has its own text, advice and label', () => {
  const reasons = ['no_address', 'refused', 'login', 'better_router', 'weak', 'shared', 'one_router', 'time', 'unknown'];
  for (const what of ['reasonText', 'troubleAdvice']) {
    assert.equal(new Set(reasons.map(reason => M[what]({ reason, about: 'Flur', hour: 3 }))).size, reasons.length, what);
  }
  assert.equal(new Set(reasons.map(M.reasonLabel)).size, reasons.length);
  assert.equal(M.reasonLabel('something new'), 'kein Hinweis');
});

test('no verdict before enough days, no warning without a device', () => {
  assert.equal(M.troubleHead(M.mockTrouble('learning')).tone, 'unknown');
  assert.equal(M.troubleHead(M.mockTrouble('empty')).tone, 'unknown');
  assert.equal(M.troubleHead(M.mockTrouble('ok')).tone, 'ok');
  assert.match(show('TroubleCard', 'ok'), /3 Geräte schlafen zwischendurch absichtlich und zählen nicht/);
});

test('switched off: no card, no section', () => {
  assert.equal(html('TroubleCard', { state: 'off' }), '');
  assert.equal(html('TroubleSection', { state: 'off' }), '');
});

test('the expert section shows values and opens the device', () => {
  const text = show('TroubleSection', 'hints');
  assert.match(text, /41 Abbrüche an 7 von 7 Tagen/);
  assert.match(text, /-79 dBm|−79 dBm/);
  assert.match(text, /besserer Router da \(Flur\)/);
  assert.match(text, /feste Uhrzeit \(3 Uhr\)/);
});

test('it only reads', async () => {
  const calls = [];
  const api = M.createIntelApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.trouble();
  assert.equal(calls[0][0], 'GET');
  assert.match(calls[0][1], /intelligence\/clients\/trouble$/);
});
