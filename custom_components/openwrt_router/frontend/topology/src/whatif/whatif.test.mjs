// What stops working without a router: wording, certain against likely, both views.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/whatif-test/bundle.mjs');

const inlineCss = {
  name: 'inline-css',
  setup(b) {
    b.onResolve({ filter: /\.css\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')), namespace: 'css-inline' }));
    b.onLoad({ filter: /.*/, namespace: 'css-inline' }, a => ({ contents: readFileSync(a.path, 'utf8'), loader: 'text' }));
  },
};

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './whatifModel';", "export * from './whatifMock';", "export { createWhatIfApi } from './whatifApi';", "export * from './WhatIf';"].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    plugins: [inlineCss], external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = el => renderToStaticMarkup(el).replace(/<style>.*?<\/style>/gs, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const answer = (id, scenario = 'default') => {
  const data = M.mockWhatIf(scenario);
  return text(React.createElement(M.OutageAnswer, { outage: data.routers.find(r => r.id === id), data }));
};
const ROWS = [
  { id: 'gw', name: 'Gateway', main: true, tone: 'ok', label: 'läuft', devices: 3 },
  { id: 'ap9', name: 'Neu', main: false, tone: 'bad', label: 'antwortet nicht', devices: 0 },
];

test('the main router takes the internet and Home Assistant with it', () => {
  const t = answer('gw');
  assert.match(t, /Das Internet ist dann für alle weg/);
  assert.match(t, /3 Router hängen daran/);
  assert.match(t, /Hängt per Funk an „aP-Küche“ · 1 Gerät vermutlich/);
  assert.match(t, /Home Assistant hängt an diesem Router/);
  assert.match(t, /9 Geräte ohne Internet/);
  assert.match(t, /Internet gibt es dort dann aber auch nicht/);
});

test('an access point: certain and likely are told apart for every device', () => {
  const t = answer('ap1');
  assert.match(t, /3 Geräte fallen dann aus Das Internet bleibt/);
  assert.match(t, /Fernseher Am Kabel dieses Routers sicher/);
  assert.match(t, /Tablet Büro Im WLAN von „aP-Büro“ vermutlich/);
  assert.match(t, /Unbekanntes Gerät \(…00:14\) Im WLAN dieses Routers unklar/);
  assert.match(t, /Zu „aP-Küche“, dort ist das Gerät jetzt zu hören vermutlich/);
  assert.match(t, /Das WLAN „Werkstatt“ sendet nur dieser Router/);
  assert.doesNotMatch(t, /dBm|DHCP/);
});

test('nothing lost, and an empty router', () => {
  assert.match(answer('ap2'), /Vermutlich fällt kein Gerät aus/);
  assert.match(answer('ap4'), /Dann fällt kein bekanntes Gerät aus/);
});

test('gaps are said openly', () => {
  const t = answer('ap1', 'gaps');
  assert.match(t, /antwortet gerade nicht/);
  assert.match(t, /Woran „aP-Garage“ hängt, ist nicht bekannt/);
  assert.match(t, /Ohne Daten: aP-Laden/);
});

test('a head for every kind of answer', () => {
  const base = M.mockWhatIf('default').routers[3];
  const head = over => M.outageHead({ ...base, ...over });
  assert.equal(head({ internet: 'part' }).tone, 'bad');
  assert.equal(head({ internet: 'unknown' }).tone, 'unknown');
  assert.equal(head({ counts: { lost: 0, cut: 0, maybe: 1, moves: 4 } }).title, 'Ein Gerät fällt dann vielleicht aus');
  assert.equal(head({ routers: [{ fate: 'cut' }] }).title, 'Dann fallen auch andere Router aus');
});

test('"Einfach": rows open on a tap, stay plain without a backend, and survive a router without data', () => {
  const api = M.createMockWhatIfApi('default');
  const initial = M.mockWhatIf('default');
  const show = props => text(React.createElement(M.RouterRows, { routers: ROWS, ...props }));
  assert.doesNotMatch(show({}), /Was wäre ohne ihn|Reihenfolge/);
  assert.match(show({ api }), /Tippe auf einen Router.*Was wäre ohne ihn\?/);
  assert.match(show({ api, initialOpen: 'gw' }), /Wird geladen/);
  assert.match(show({ api, initial, initialOpen: 'gw' }), /Internet ist dann für alle weg/);
  assert.match(show({ api, initial, initialOpen: 'ap9' }), /gerade keine Daten/);
  assert.match(show({ api, initial }), /aP-Keller aP-Küche aP-Flur Gateway/);
  assert.doesNotMatch(show({ api, initial: M.mockWhatIf('single') }), /Beste Reihenfolge/);
});

test('"Experte": all routers side by side, details with the basis', () => {
  const api = M.createMockWhatIfApi('default');
  const initial = M.mockWhatIf('default');
  const t = text(React.createElement(M.WhatIfTab, { api, initial, initialOpen: 'ap1' }));
  assert.match(t, /jetzt zu hören, -64 dBm/);
  assert.match(t, /Anmeldung in den letzten 24 h/);
  assert.match(t, /Fernseher \(…00:11\)/);
  assert.match(t, /Was hier nicht zu sehen ist/);
  assert.match(text(React.createElement(M.OutageSection, { api, initial, routerId: 'gw' })), /Wenn dieser Router ausfällt/);
});

test('it only reads', async () => {
  const calls = [];
  const api = M.createWhatIfApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.load();
  assert.deepEqual(Object.keys(api), ['load']);
  assert.equal(calls[0][0], 'GET');
  assert.equal(calls[0][1], 'openwrt_topology/what_if');
});
