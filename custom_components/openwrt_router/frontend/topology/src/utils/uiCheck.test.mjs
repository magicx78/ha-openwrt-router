// Fixes from the browser check of panel 1.59.1 (2026-12-06): the "Warnungen"
// filter, German signal quality, status text in the AP detail, aria-pressed
// on the overlay switches, search hits, the CPU chart's last time label.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/uicheck-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './topologyFilter';",
        "export { signalQualityText } from '../layout';",
        "export { StatusBar } from '../components/StatusBar';",
        "export { DetailPanel } from '../components/DetailPanel';",
        "export { ClientStrip } from '../components/ClientStrip';",
        "export { timeLabelAlign, timeLabelCount } from '../components/SpeedChart';",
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
const none = { critical: 0, warning: 0, info: 0 };

test('P3-6: "Warnungen" keeps an AP with the ⚠ badge or a status warning', () => {
  const ok = { status: 'online', incidents: none };
  assert.equal(M.apHiddenByFilter('warnings', ok, 0), true, 'nothing to warn about: hidden');
  assert.equal(M.apHiddenByFilter('warnings', ok, 1), false, 'a client with a warning: shown');
  assert.equal(M.apHiddenByFilter('warnings', { status: 'online', incidents: { ...none, warning: 1 } }, 0), false, 'badge: shown');
  assert.equal(M.apHiddenByFilter('warnings', { status: 'online', incidents: { ...none, info: 2 } }, 0), false, 'info badge: shown');
  assert.equal(M.apHiddenByFilter('warnings', { status: 'warning' }, 0), false);
  assert.equal(M.apHiddenByFilter('warnings', { status: 'offline' }, 0), false);
  assert.equal(M.apHiddenByFilter('clients', { status: 'offline' }, 3), true);
  assert.equal(M.apHiddenByFilter('all', ok, 0), false);
  assert.equal(M.apHiddenByFilter('aps', ok, 0), false);
});

test('P3-7: signal quality in German', () => {
  assert.equal(M.signalQualityText(-50), 'sehr gut');
  assert.equal(M.signalQualityText(-60), 'gut');
  assert.equal(M.signalQualityText(-70), 'mäßig');
  assert.equal(M.signalQualityText(-85), 'schlecht');
});

const apData = {
  id: 'ap1', name: 'AP 1', model: 'Cudy', ip: '192.0.2.11', uplinkType: 'mesh', uplinkTo: 'gw',
  clientCount: 1, backhaulSignal: -52, status: 'warning',
};

test('P3-7/P3-9: AP detail says the quality in German and the status as text', () => {
  const client = { id: 'c1', name: 'Phone', status: 'offline', band: '5 GHz' };
  const out = renderToStaticMarkup(React.createElement(M.DetailPanel, {
    entity: { type: 'ap', data: apData, clients: [client] }, onClose: noop,
  }));
  assert.match(out, /<span>Qualität<\/span><span>sehr gut<\/span>/);
  assert.doesNotMatch(out, />(excellent|good|fair|poor)</);
  assert.match(out, /<span>Status<\/span><span><span[^>]*><span class="status-dot warning"><\/span>Warnung<\/span><\/span>/);
  assert.match(out, /role="img" aria-label="Offline" title="Offline"/, 'client dot has a name');
});

test('P3-9: overlay switches and filters carry aria-pressed', () => {
  const out = renderToStaticMarkup(React.createElement(M.StatusBar, {
    filter: 'warnings', searchQuery: '', totalNodes: 3, onlineNodes: 3, totalClients: 4, warningCount: 0, pingMs: null,
    trafficMode: false, heatmapMode: true, ghostMode: false, vlanMode: true, healthMode: false, groupBy: 'none',
    onFilterChange: noop, onSearchChange: noop, onFitView: noop, onToggleTraffic: noop, onToggleHeatmap: noop,
    onToggleGhost: noop, onToggleVlan: noop, onToggleHealth: noop, onGroupByChange: noop,
  }));
  const pressed = name => out.match(new RegExp(`aria-pressed="(true|false)" aria-label="${name}"`))?.[1];
  assert.equal(pressed('Health-Modus'), 'false');
  assert.equal(pressed('WLAN-Heatmap'), 'true');
  assert.equal(pressed('Ghost-Modus \\(verschwundene Geräte\\)'), 'false');
  assert.equal(pressed('VLAN-Overlay'), 'true');
  assert.equal(pressed('Traffic-Overlay'), 'false');
  assert.match(out, /class="filter-btn active" aria-pressed="true">Warnungen/);
  assert.match(out, /aria-label="Ansicht anpassen"/);
});

test('Alt-11: a running search rings the clients left on the cards', () => {
  const clients = [{ id: 'c1', name: 'Phone', status: 'online', category: 'smartphone', signal: -60, ip: '', band: '' }];
  const strip = hits => renderToStaticMarkup(React.createElement(M.ClientStrip, { clients, dimmed: false, onSelectClient: noop, searchHits: hits }));
  assert.match(strip(true), /class="client-dot online client-dot--hit"/);
  assert.doesNotMatch(strip(false), /client-dot--hit/);
});

test('P3-12: the last time label of the CPU chart ends at its tick (was cut off: "08:3")', () => {
  assert.equal(M.timeLabelAlign(0, 3), 'center');
  assert.equal(M.timeLabelAlign(2, 3), 'center');
  assert.equal(M.timeLabelAlign(3, 3), 'right');
  assert.equal(M.timeLabelAlign(1, 1), 'right');
  // steps at least 48 px apart: the right-aligned last label never runs into the one before
  assert.equal(M.timeLabelCount(1, 230), 1);
  assert.equal(M.timeLabelCount(30, 260), 5);
  assert.equal(M.timeLabelCount(30, 600), 6);
  assert.equal(M.timeLabelCount(0, 260), 1);
});

test('a running search dims the cards without a hit', () => {
  assert.equal(M.cardMatchesSearch('', ['Flur'], 0), true);
  assert.equal(M.cardMatchesSearch(' flur ', ['AP Flur', '192.0.2.2'], 0), true);
  assert.equal(M.cardMatchesSearch('handy', ['AP Flur', undefined], 1), true);
  assert.equal(M.cardMatchesSearch('handy', ['AP Flur', undefined], 0), false);
});

test('equal evidence is one row with its number and time span', () => {
  const rows = M.groupEvidence([
    { ts: 10, kind: 'cpu', event: null }, { ts: 30, kind: 'cpu', event: null },
    { ts: 20, kind: 'wan', event: { id: 'e1' } }, { ts: 20, kind: 'cpu', event: null },
  ]);
  assert.deepEqual(rows, [
    { kind: 'cpu', stored: false, count: 3, first: 10, last: 30 },
    { kind: 'wan', stored: true, count: 1, first: 20, last: 20 },
  ]);
});

test('phone width: client names and wiring targets get their own line instead of being cut off', () => {
  const css = readFileSync(join(here, '../topology.css'), 'utf8');
  const start = css.indexOf('/* Clients and wiring on a phone');
  const block = css.slice(start, css.indexOf('ALERTS VIEW', start));
  assert.ok(start > css.indexOf('.client-row__ap {') && start > css.indexOf('.wiring-row {'), 'after the desktop rules, so it wins');
  assert.match(block, /@media \(max-width: 480px\)/);
  assert.match(block, /\.client-row \{ flex-wrap: wrap;/);
  assert.match(block, /\.wiring-row \{\s*min-width: 0;/);
});

test('a count of zero has no warning colour in the diagnosis', () => {
  const css = readFileSync(join(here, '../topology.css'), 'utf8');
  assert.ok(css.indexOf('.diag-pill--zero {') > css.indexOf('.diag-pill--info '), 'after the severity colours, so it wins');
  assert.match(css, /\.diag-pill--zero \{ background: rgba\(var\(--rgb-ink\), 0\.06\)/);
});
