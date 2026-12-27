// Fixes from the look through the real panel 1.59.14 (2026-12-27).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/panelcheck-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { matchesClientStatus } from './topologyFilter';",
        "export { kindLabel } from './intel';",
        "export { StatusBar } from '../components/StatusBar';",
        "export { ClientsView } from '../components/ClientsView';",
        "export { signalText, meanSignal } from '../layout';",
        "export { AlertsView } from '../components/AlertsView';",
        "export { TrafficView } from '../components/TrafficView';",
        "export { DetailPanel } from '../components/DetailPanel';",
        "export { WifiPanel } from '../components/DiagnoseView';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const render = (type, props) => renderToStaticMarkup(React.createElement(type, props));
const client = (id, extra = {}) => ({
  id, name: `Client ${id}`, hostname: `host-${id}`, ip: '192.0.2.50', mac: id, apId: 'gw', category: 'other',
  signal: -73, band: '2.4 GHz', status: 'warning', isWifiClient: true, ...extra,
});
const net = clients => ({
  gateway: { id: 'gw', name: 'Gateway', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime: '1d', status: 'online', pingMs: 12 },
  accessPoints: [], clients,
});

test('client filter: a weak signal is online, only "offline" is offline', () => {
  assert.equal(M.matchesClientStatus('warning', 'online'), true);
  assert.equal(M.matchesClientStatus('warning', 'offline'), false);
  assert.equal(M.matchesClientStatus('warning', 'warning'), true);
  assert.equal(M.matchesClientStatus('online', 'warning'), false);
  assert.equal(M.matchesClientStatus('offline', 'offline'), true);
  assert.equal(M.matchesClientStatus('offline', 'online'), false);
});

test('health pill: red only for critical problems, not for many warnings', () => {
  const bar = (warningCount, criticalCount) => render(M.StatusBar, {
    filter: 'all', searchQuery: '', totalNodes: 3, onlineNodes: 3, totalClients: 4, warningCount, criticalCount,
    pingMs: null, trafficMode: false, heatmapMode: false, ghostMode: false, vlanMode: false, healthMode: false,
    groupBy: 'none', onFilterChange: noop, onSearchChange: noop, onFitView: noop, onToggleTraffic: noop,
    onToggleHeatmap: noop, onToggleGhost: noop, onToggleVlan: noop, onToggleHealth: noop, onGroupByChange: noop,
  });
  assert.match(bar(9, 0), /health-warn/);
  assert.match(bar(1, 1), /health-crit/);
  assert.match(bar(0, 0), /health-ok/);
});

test('alerts: German plural and the reason of a client warning', () => {
  const html = render(M.AlertsView, {
    data: net([client('a'), client('b')]), onSelectGateway: noop, onSelectAP: noop, onSelectClient: noop,
  });
  assert.match(html, />2 Clients mit Warnung</);
  assert.match(html, /Signal mäßig: -73 dBm · 192\.0\.2\.50/);
});

test('client traffic: what the AP sends is the download', () => {
  const c = client('a', { rxBytes: 300e6, txBytes: 13.4e9 });
  const tab = render(M.TrafficView, { data: net([c]), onHighlightClient: noop });
  assert.match(tab, /↓13,4 GB/);
  assert.match(tab, /↑300,0 MB/);
  const panel = render(M.DetailPanel, { entity: { type: 'client', data: c, apName: 'Gateway' }, onClose: noop });
  assert.match(panel, />↓<.*?13,4 GB.*?>↑<.*?300,0 MB/);
});

test('event kinds have German labels; an unknown one stays readable', () => {
  assert.equal(M.kindLabel('wifi.reconnect'), 'WLAN-Gerät verbindet sich neu');
  assert.equal(M.kindLabel('system.log_gap'), 'Lücke im Protokoll des Routers');
  assert.equal(M.kindLabel('wifi.something_new'), 'wifi something new');
});

test('conspicuous clients show the name, and the MAC alone without one', () => {
  const row = mac => ({ mac, router: 'r', router_name: 'AP', events: 3, reconnects: 2, auth_errors: 0 });
  const html = render(M.WifiPanel, {
    summary: { routers: [], wifi: { top_clients: [row('AA:00:00:00:00:01'), row('AA:00:00:00:00:02')] } },
    incidents: [], routerFilter: null, onOpen: noop,
    clientNames: new Map([['AA:00:00:00:00:01', 'Steckdose'], ['AA:00:00:00:00:02', 'aa:00:00:00:00:02']]),
  });
  assert.match(html, /Steckdose<span[^>]*>AA:00:00:00:00:01</);
  assert.equal(html.split('AA:00:00:00:00:02').length, 2);
});

test('device row wraps, so the load bar cannot squeeze the name away', () => {
  const css = readFileSync(join(here, '../topology.css'), 'utf8');
  assert.match(css.match(/\n\.device-row \{[^}]*\}/)[0], /flex-wrap: wrap/);
});

test('without a reading no signal is shown, and none counts in the mean', () => {
  const silent = client('a', { signal: -65, signalKnown: false, status: 'online' });
  assert.equal(M.signalText(silent), 'nicht gemessen');
  assert.equal(M.meanSignal([silent, client('b', { signal: -50 })]), -50);
  assert.equal(M.meanSignal([silent]), null);
  const html = render(M.ClientsView, { data: net([silent]), onSelectClient: noop });
  assert.match(html, /nicht gemessen/);
  assert.doesNotMatch(html, /dBm<|signal-bar__seg/);
});
