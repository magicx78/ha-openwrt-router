// View "Einfach" and the switch to "Experte" (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/simple-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './viewMode';",
        "export * from './simpleModel';",
        "export { SimpleView } from './SimpleView';",
        "export { PanelRoot } from './PanelRoot';",
        "export { collectProblems, collectAlerts } from '../useAlerts';",
        "export { SettingsView } from '../components/SettingsView';",
        "export { TopologyView } from '../TopologyView';",
        "export { MOCK_DATA } from '../mockData';",
        "export { adaptSnapshot } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const client = (id, signal, extra = {}) => ({
  id, name: `Gerät ${id}`, hostname: `host-${id}`, ip: '192.0.2.50', mac: 'de:ad:be:ef:00:01', apId: 'gw',
  category: 'other', signal, band: '5 GHz', status: signal < -70 ? 'warning' : 'online', ...extra,
});
const ap = (id, extra = {}) => ({
  id, name: `AP ${id}`, model: 'Test', ip: '192.0.2.2', uplinkType: 'wired', uplinkTo: 'gw', clientCount: 0,
  backhaulSignal: -50, status: 'online', ...extra,
});
const net = ({ gateway = {}, accessPoints = [], clients = [], ...rest } = {}) => ({
  timestamp: '2026-12-27T10:00:00Z',
  gateway: { id: 'gw', name: 'Router Test', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime: '', status: 'online', wanConnected: true, pingMs: 12, ...gateway },
  accessPoints, clients, switchNodes: [], ...rest,
});
const store = (init = {}) => {
  const m = new Map(Object.entries(init));
  return { getItem: k => m.get(k) ?? null, setItem: (k, v) => { m.set(k, v); } };
};
const plain = data => M.plainProblems(M.collectProblems(data));
const head = data => M.headline(data, plain(data));
const simple = data => renderToStaticMarkup(React.createElement(M.SimpleView, { data, onViewChange: noop, onOpenAlerts: noop }));
const root = isAdmin => renderToStaticMarkup(React.createElement(M.PanelRoot, { data: net(), isAdmin }));

test('admins start with "Experte", everybody else with "Einfach"; a saved choice wins', () => {
  assert.equal(M.initialViewMode(true, null), 'expert');
  assert.equal(M.initialViewMode(false, null), 'simple');
  assert.equal(M.initialViewMode(true, 'simple'), 'simple');
  assert.equal(M.initialViewMode(false, 'expert'), 'expert');
  assert.match(root(false), /simple-app/);
  assert.doesNotMatch(root(true), /simple-app/);
  assert.match(root(true), /topo-sidebar/);
});

test('the choice is remembered; junk or a blocked storage never throws', () => {
  const s = store();
  M.saveViewMode('simple', s);
  assert.equal(M.loadViewMode(s), 'simple');
  assert.equal(M.loadViewMode(store({ [M.VIEW_KEY]: 'admin' })), null);
  const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  assert.equal(M.loadViewMode(blocked), null);
  assert.doesNotThrow(() => M.saveViewMode('expert', blocked));
});

test('the switch is reachable from both views and from the settings', () => {
  assert.match(simple(net()), /aria-pressed="true"[^>]*>Einfach<.*aria-pressed="false"[^>]*>Experte</);
  const expert = props => renderToStaticMarkup(React.createElement(M.TopologyView, { data: net(), ...props }));
  assert.match(expert({ onViewChange: noop }), /status-bar__simple/);
  assert.match(expert({ onViewChange: noop, initialTab: 'clients' }), /status-bar__simple/);
  assert.doesNotMatch(expert({}), /status-bar__simple/);
  assert.match(renderToStaticMarkup(React.createElement(M.SettingsView, { onViewChange: noop })), /ändert keine Rechte/);
});

test('Internet: says only what the data says', () => {
  const label = gateway => M.internetInfo(net({ gateway })).label;
  assert.equal(label({}), 'Internet läuft');
  assert.equal(label({ pingMs: undefined }), 'Internet läuft');
  assert.equal(label({ pingMs: 250 }), 'Reagiert langsam');
  assert.equal(label({ pingMs: null }), 'Antwortet nicht');
  assert.equal(label({ wanConnected: false, pingMs: null }), 'Kein Internet');
  assert.equal(label({ wanConnected: false, pingMs: 12 }), 'Internet läuft');
  // before the first ping "Kein Internet" would stand next to "Probleme: Keine"
  assert.equal(label({ wanConnected: false, pingMs: undefined }), 'Unbekannt');
  assert.equal(label({ wanConnected: undefined, pingMs: undefined }), 'Unbekannt');
  assert.equal(label({ status: 'offline' }), 'Unbekannt');
  assert.equal(M.internetInfo(net({ noRouters: true })).label, 'Unbekannt');
});

test('reception: three steps; none for cable, old data or a missing reading', () => {
  assert.deepEqual([-50, -65, -66, -75, -76].map(s => M.receptionOf(client('a', s))), ['gut', 'gut', 'mittel', 'mittel', 'schwach']);
  assert.equal(M.receptionOf(client('a', -65, { connectionType: 'wired' })), null);
  assert.equal(M.receptionOf(client('a', -65, { signalKnown: false })), null);
  assert.equal(M.receptionOf(client('a', -50, { stale: true })), null);
  assert.equal(M.connectionOf(client('a', -65, { band: '', isWifiClient: false })), 'unknown');
});

test('a Wi-Fi client without a reading keeps no invented reception through the adapter', () => {
  const data = M.adaptSnapshot({
    generated_at: '2026-12-27T10:00:00Z', edges: [], interfaces: [], meta: {},
    nodes: [
      { id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: { ping_ms: null, ping_pending: true } },
      { id: 'c1', type: 'client', label: 'c1', attributes: { mac: 'de:ad:be:ef:00:01', signal: null, is_wifi_client: true, connection_type: 'wireless' } },
    ],
    clients: [],
  });
  assert.equal(data.clients.length, 1);
  assert.equal(data.clients[0].signalKnown, false);
  assert.equal(M.receptionOf(data.clients[0]), null);
  // first poll after a start: no ping yet is unknown, not a problem
  assert.equal(M.collectProblems(data).total, 0);
  assert.equal(head(data).tone, 'unknown');
});

test('search: name, IP and MAC in every usual spelling', () => {
  const list = [client('a', -50, { name: 'Küche', mac: 'de:ad:be:ef:00:01' }), client('b', -50, { name: 'Büro', mac: 'de:ad:be:ef:00:02', ip: '192.0.2.77' })];
  const ids = q => M.findDevices(list, q).map(c => c.id).join();
  assert.equal(ids(''), 'b,a');
  assert.equal(ids(' küche '), 'a');
  assert.equal(ids('0.2.77'), 'b');
  for (const q of ['DE:AD:BE:EF:00:02', 'de-ad-be-ef-00-02', 'deadbeef0002', 'dead.beef.0002']) assert.equal(ids(q), 'b', q);
  assert.equal(ids('gibt es nicht'), '');
});

test('plain problems add up to the number of the expert view', () => {
  const nets = [
    net(),
    M.MOCK_DATA,
    net({ gateway: { status: 'offline' }, accessPoints: [ap('1', { status: 'offline' }), ap('2', { status: 'warning' })] }),
    net({ gateway: { status: 'warning', cpuLoad: 95, memUsage: 95, pingMs: 300, wanTraffic: { downstream_bps: 950e6 } } }),
    net({ gateway: { pingMs: null }, accessPoints: [ap('1', { clientCount: 40, uplinkType: 'mesh', backhaulSignal: -85 })], clients: [client('a', -72), client('b', -85), client('c', -50, { status: 'offline' })] }),
  ];
  for (const data of nets) {
    const p = M.collectProblems(data);
    assert.equal(plain(data).reduce((n, g) => n + g.count, 0), p.total);
    const alerts = M.collectAlerts(data).filter(a => a.severity !== 'info');
    for (const a of alerts) assert.notEqual(M.kindOfAlert(a), 'other', `${a.id} has no plain text`);
  }
});

test('a rule of the future is still shown, never dropped', () => {
  assert.equal(M.kindOfAlert({ id: 'gw-new-rule' }), 'other');
});

test('headline: worst first, poor reception alone is no alarm', () => {
  assert.equal(head(net()).title, 'Alles in Ordnung');
  assert.equal(head(net({ gateway: { wanConnected: false, pingMs: null } })).title, 'Kein Internet');
  assert.deepEqual(head(net({ clients: [client('a', -85)], accessPoints: [ap('1', { status: 'offline' })] })),
    { tone: 'bad', title: 'Ein Router antwortet nicht', sub: 'Das Internet läuft trotzdem.' });
  const weak = head(net({ clients: [client('a', -85), client('b', -72)] }));
  assert.deepEqual([weak.tone, weak.title, weak.sub], ['ok', 'Internet und Router laufen', '2 Geräte haben keinen guten Empfang.']);
  assert.equal(head(net({ clients: [client('a', -85)], gateway: { pingMs: 300 } })).title, 'Das Internet reagiert langsam');
  assert.equal(head(net({ noRouters: true })).title, 'Noch kein Router gefunden');
  const unknown = head(net({ gateway: { wanConnected: undefined, pingMs: undefined } }));
  assert.equal(unknown.tone, 'unknown', 'nothing measured is not "Alles in Ordnung"');
});

test('the page uses no jargon and the same problem number', () => {
  const html = simple(M.MOCK_DATA);
  assert.match(html, /3 Probleme</);
  const text = html.replace(/<[^>]*>/g, ' ');
  assert.doesNotMatch(text, /dBm|VLAN|\bCPU\b|\bRAM\b|\bWAN\b|Backhaul|Topologie|\bping\b/i);
});

test('long lists start short, an empty network says so', () => {
  const many = net({ clients: Array.from({ length: 12 }, (_, i) => client(`${i}`, -50)) });
  assert.equal((simple(many).match(/class="simple-device"/g) ?? []).length, 8);
  assert.match(simple(many), /Alle 12 Geräte anzeigen/);
  assert.match(simple(net()), /Gerade ist kein Gerät verbunden/);
});

test('phones: search text of 16 px (no iOS zoom), large targets', () => {
  const css = readFileSync(join(here, 'simple.css'), 'utf8');
  assert.match(css, /\.simple-search input \{[^}]*font-size: 16px/);
  assert.match(css, /\.simple-device summary \{[^}]*min-height: 56px/);
});
