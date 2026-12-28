// Devices on their best router: wording, who sees the card, honest limits.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/choice-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './choiceModel';", "export * from './choiceMock';", "export { createChoiceApi } from './choiceApi';", "export { ChoiceCard, ChoiceSection } from './ChoiceCard';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const show = (what, scenario) => renderToStaticMarkup(
  React.createElement(M[what], { api: M.createMockChoiceApi(scenario), initial: M.mockChoice(scenario) }),
).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('the simple card names device, both routers and what to do, without dBm', () => {
  const text = show('ChoiceCard', 'hints');
  assert.match(text, /2 Geräte sind nicht gut verbunden/);
  assert.match(text, /Verbunden mit „Hauptrouter“, bei „Flur“/);
  assert.match(text, /35 Anmeldungen/);
  assert.match(text, /nicht gemessen/);
  assert.doesNotMatch(text, /dBm|usteer|802\.11/);
});

test('nothing found is not "all good": the limit stands next to it', () => {
  const text = show('ChoiceCard', 'ok');
  assert.match(text, /Kein Gerät am falschen Router gefunden/);
  assert.match(text, /Für 9 von 24 Geräten/);
  assert.match(show('ChoiceCard', 'unknown'), /Noch keine Aussage/);
});

test('one router alone: no card, no section', () => {
  assert.equal(show('ChoiceCard', 'single'), '');
  assert.equal(show('ChoiceSection', 'single'), '');
});

test('the expert section shows values, causes and gaps', () => {
  const text = show('ChoiceSection', 'hints');
  assert.match(text, /-78 dBm/);
  assert.match(text, /Flur, -58 dBm/);
  assert.match(text, /usteer fehlt auf Flur/);
  assert.match(text, /zwei Funkmodulen/);
});

test('every cause has a label, an unknown one stays unclear', () => {
  for (const cause of ['no_steering', 'two_radios', 'no_hint', 'device', 'position']) {
    assert.notEqual(M.causeLabel({ cause, cause_router: 'Flur' }), 'Unklar', cause);
  }
  assert.equal(M.causeLabel({ cause: 'something new' }), 'Unklar');
});

test('it only reads', async () => {
  const calls = [];
  const api = M.createChoiceApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.load();
  assert.deepEqual(Object.keys(api), ['load']);
  assert.equal(calls[0][0], 'GET');
  assert.match(calls[0][1], /wifi\/router_choice$/);
});
