// Switches for VPN, DynDNS and port forwards: the call and the texts of a refusal (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/remote-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from './switchApi'; export { SwitchControl } from './SwitchControl';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

test('a press is one Home Assistant action on that entity', async () => {
  const calls = [];
  const set = M.createSetSwitch(() => ({ callService: async (...args) => { calls.push(args); } }));
  await set('switch.a', false);
  await set('switch.a', true);
  await set('switch.a', true, 4);
  assert.deepEqual(calls, [
    ['switch', 'turn_off', {}, { entity_id: 'switch.a' }, false],
    ['switch', 'turn_on', {}, { entity_id: 'switch.a' }, false],
    ['openwrt_router', 'open_for', { duration: { hours: 4 } }, { entity_id: 'switch.a' }, false],
  ]);
  await assert.rejects(M.createSetSwitch(() => null)('switch.a', true));
  await assert.rejects(M.createSetSwitch(() => ({}))('switch.a', true));
});

test('a refusal is said in plain words, anything unknown never as a success', () => {
  assert.match(M.switchErrorText({ translation_key: 'remote_not_allowed' }), /nur Administratoren/);
  assert.match(M.switchErrorText({ translation_key: 'port_forward_gone' }), /nicht mehr/);
  // It is open and the longer time holds: never "did not work".
  assert.match(M.switchErrorText({ translation_key: 'end_not_proven' }), /^Die längere Zeit gilt/);
  assert.equal(M.switchErrorKey({ translation_key: 'tunnel_in_use' }), 'tunnel_in_use');
  for (const err of [null, 'x', new Error('raw text'), { translation_key: 7 }]) {
    assert.equal(M.switchErrorText(err), 'Das hat nicht geklappt. Der Router hat die Änderung nicht bestätigt.');
  }
});

test('the end of a limited time, with the day unless it is today', () => {
  const now = new Date(2026, 11, 28, 12, 0);
  assert.equal(M.untilText(new Date(2026, 11, 28, 14, 30).toISOString(), now), '14:30');
  assert.equal(M.untilText(new Date(2026, 11, 29, 9, 5).toISOString(), now), '29.12. 09:05');
  const html = on => renderToStaticMarkup(React.createElement(M.SwitchControl, {
    entity: 'switch.a', name: 'x', on, offText: 'a', onText: 'b', setSwitch: async () => {}, onDone: () => {}, openUntil: new Date().toISOString(),
  }));
  assert.match(html(true), /Schaltet sich von selbst aus/);
  assert.doesNotMatch(html(false), /von selbst/);
});

test('buttons for one and for all have different words', () => {
  const html = renderToStaticMarkup(React.createElement(M.SwitchControl, {
    entity: 'switch.a', name: 'DuckDNS', on: true, offText: 'a', onText: 'b', offLabel: 'Alle ausschalten', setSwitch: async () => {}, onDone: () => {},
  }));
  assert.match(html, />Alle ausschalten</);
  assert.match(M.switchErrorText({ translation_key: 'vpn_access_gone' }), /nicht mehr/);
});

test('the button names what it switches', () => {
  const html = on => renderToStaticMarkup(React.createElement(M.SwitchControl, {
    entity: 'switch.a', name: 'VPN wg0', on, offText: 'a', onText: 'b', setSwitch: async () => {}, onDone: () => {},
  }));
  assert.match(html(true), /aria-label="VPN wg0 ausschalten"[^>]*>Ausschalten</);
  assert.match(html(false), /aria-label="VPN wg0 einschalten"[^>]*>Einschalten</);
});
