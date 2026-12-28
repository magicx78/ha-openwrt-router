// One problem count for status bar, sidebar, footer and "Alarme" tab
// (field check of 2026-12-21: "4 Probleme" on top, "11 Probleme" in the tab).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/problems-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { collectProblems } from '../useAlerts';",
        "export { AlertsView } from '../components/AlertsView';",
        "export { GlobalFooter } from '../components/GlobalFooter';",
        "export { TopologyView } from '../TopologyView';",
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
// status as api.ts derives it: "warning" below -70 dBm; the alert starts below -80
const client = (id, signal, extra = {}) => ({
  id, name: `Client ${id}`, hostname: `host-${id}`, ip: '192.0.2.50', mac: id, apId: 'gw', category: 'other',
  signal, band: '2.4 GHz', status: signal < -70 ? 'warning' : 'online', ...extra,
});
const ap = (id, extra = {}) => ({
  id, name: id, model: 'Test', ip: '192.0.2.2', uplinkType: 'lan', uplinkTo: 'gw', clientCount: 1,
  backhaulSignal: 0, status: 'online', ...extra,
});
const net = ({ gateway = {}, accessPoints = [], clients = [], ...rest } = {}) => ({
  gateway: { id: 'gw', name: 'Gateway', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime: '1d', status: 'online', pingMs: 12, ...gateway },
  accessPoints, clients, ...rest,
});

const FIELD = net({
  clients: [-88, -83, -81, -89, -71, -73, -76, -60].map((dbm, i) => client(`c${i}`, dbm)),
});

const tab = data => renderToStaticMarkup(React.createElement(M.AlertsView, {
  data, onSelectGateway: noop, onSelectAP: noop, onSelectClient: noop,
}));
const rows = html => (html.match(/class="alert-row alert-/g) ?? []).length;
const footer = data => renderToStaticMarkup(React.createElement(M.GlobalFooter, { data, onHighlightClient: noop }));
const footerText = data => footer(data).match(/class="footer-status__text[^>]*>([^<]*)</)[1];

// 2026-12-28: "10 Probleme" on top while every router ran; all ten were
// devices with weak reception that worked. Reception is a hint since then.
test('field case: 7 devices with weak or fair reception are 7 hints and no problem', () => {
  const p = M.collectProblems(FIELD);
  assert.equal(p.hints.length, 4);
  assert.equal(p.hintClients.length, 3, 'the four with an alert are not listed twice');
  assert.equal(p.total, 0);
  assert.match(tab(FIELD), /0 Probleme · 7 Hinweise</);
  assert.equal(rows(tab(FIELD)), 7);
  assert.equal(footerText(FIELD), 'Alles in Ordnung');
});

test('a Wi-Fi client whose band the router does not name is not counted as cabled', () => {
  const [a, b] = FIELD.clients;
  const out = footer(net({ clients: [{ ...a, band: '', isWifiClient: true }, { ...b, band: '', isWifiClient: undefined }] }));
  assert.match(out, /<span>Kabel<\/span><span class="footer-donut__count">1</);
  assert.match(out, /<span>WLAN, Band unbekannt<\/span><span class="footer-donut__count">1</);
  assert.doesNotMatch(footer(FIELD), /Band unbekannt/);
});

test('the whole panel shows the same number: status bar, filter and sidebar badge', () => {
  const data = { ...FIELD, gateway: { ...FIELD.gateway, cpuLoad: 95, memUsage: 95 } };
  const html = renderToStaticMarkup(React.createElement(M.TopologyView, { data }));
  assert.match(html, /class="status-bar__health [^>]*>.*?<span>2 Probleme<\/span>/);
  assert.match(html, /class="filter-btn__badge">2</);
  assert.match(html, /aria-label="Alarme \(2\)"/);
});

test('an offline AP or gateway is one problem, not two', () => {
  const data = net({ gateway: { status: 'offline' }, accessPoints: [ap('ap1', { status: 'offline' })] });
  const p = M.collectProblems(data);
  assert.deepEqual([p.total, p.criticalCount, p.warningCount], [2, 2, 0]);
  assert.equal(rows(tab(data)), 2);
  assert.equal(footerText(data), '2 kritisch');
});

test('two different alerts on one device stay two problems', () => {
  const data = net({ gateway: { status: 'warning', cpuLoad: 95, memUsage: 95 } });
  assert.equal(M.collectProblems(data).total, 2);
  assert.equal(rows(tab(data)), 2);
});

test('a status without an alert counts; a warning alert never hides "offline"', () => {
  const data = net({
    accessPoints: [ap('ap1', { status: 'warning' })],
    clients: [client('c1', -85, { status: 'offline' })],
  });
  const p = M.collectProblems(data);
  assert.deepEqual([p.total, p.criticalCount, p.warningCount], [2, 1, 1]);
  assert.equal(rows(tab(data)), 3, 'and its weak signal as a hint');
  assert.equal(footerText(data), '1 kritisch, 1 Warnung');
});

test('"Möglicher Router/Repeater" is a listed hint, not a problem', () => {
  const only = net({ clients: [client('c1', -50, { name: 'repeater-og', hostname: 'repeater-og' })] });
  assert.equal(M.collectProblems(only).total, 0);
  assert.match(tab(only), /0 Probleme · 1 Hinweis</);
  assert.match(tab(only), /Möglicher Router\/Repeater: repeater-og/);
  assert.equal(footerText(only), 'Alles in Ordnung');
  // the hint does not cover the device's weak signal
  const weak = net({ clients: [client('c1', -75, { name: 'repeater-og', hostname: 'repeater-og' })] });
  assert.equal(M.collectProblems(weak).hintClients.length, 1);
});

test('nothing open: zero; the panel is there, but no router answers: one', () => {
  assert.match(tab(net()), /0 Probleme/);
  assert.match(tab(net()), /keine Alarme/);
  assert.equal(M.collectProblems(net({ noRouters: true, gateway: { status: 'offline', pingMs: null } })).total, 1);
});
