// Small display rules found by the browser check of 2026-12-06: German
// singular/plural in the status pill, a dash for a missing detail value
// (uptime) and texts for the Self-Healing audit types in the Zeitreise tab.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/format-test/bundle.mjs');
const CSS = readFileSync(join(here, '../topology.css'), 'utf8');
const rule = sel => CSS.match(new RegExp(`(?:^|\\n)${sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} \\{([^}]*)\\}`))?.[1] ?? '';

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './format';",
        "export { StatusBar } from '../components/StatusBar';",
        "export { GatewayNode } from '../components/GatewayNode';",
        "export { titleOf, isFallbackTitle } from '../enterprise/timemachine/tmLogic';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

test('countLabel: singular only for exactly one', () => {
  assert.equal(M.countLabel(1, 'Problem', 'Probleme'), '1 Problem');
  assert.equal(M.countLabel(0, 'Problem', 'Probleme'), '0 Probleme');
  assert.equal(M.countLabel(3, 'Problem', 'Probleme'), '3 Probleme');
});

const noop = () => {};
const bar = warningCount => renderToStaticMarkup(React.createElement(M.StatusBar, {
  filter: 'all', searchQuery: '', totalNodes: 3, onlineNodes: 3, totalClients: 4, warningCount, pingMs: null,
  trafficMode: false, heatmapMode: false, ghostMode: false, vlanMode: false, healthMode: false, groupBy: 'none',
  onFilterChange: noop, onSearchChange: noop, onFitView: noop, onToggleTraffic: noop, onToggleHeatmap: noop,
  onToggleGhost: noop, onToggleVlan: noop, onToggleHealth: noop, onGroupByChange: noop,
}));

test('status pill: "1 Problem", "3 Probleme", "OK"', () => {
  assert.match(bar(1), /<span>1 Problem<\/span>/);
  assert.match(bar(3), /<span>3 Probleme<\/span>/);
  assert.match(bar(0), /<span>OK<\/span>/);
  assert.doesNotMatch(bar(1), /1 Probleme/);
});

test('valueOrDash: dash for missing or empty, value otherwise', () => {
  assert.equal(M.valueOrDash(''), M.NO_VALUE);
  assert.equal(M.valueOrDash(undefined), M.NO_VALUE);
  assert.equal(M.valueOrDash(null), M.NO_VALUE);
  assert.equal(M.valueOrDash('12d 4h'), '12d 4h');
  assert.equal(M.valueOrDash(0), 0); // a real zero stays
});

test('gateway card: uptime without a value shows the dash', () => {
  const gw = uptime => renderToStaticMarkup(React.createElement(M.GatewayNode, {
    gateway: { id: 'gw', name: 'Gateway', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime, status: 'online' },
    selected: false, onSelect: noop,
  }));
  assert.match(gw(''), /<span class="rc-label">Uptime<\/span><span class="rc-value">—<\/span>/);
  assert.match(gw('1d 2h'), /<span class="rc-label">Uptime<\/span><span class="rc-value">1d 2h<\/span>/);
});

test('Zeitreise: every Self-Healing audit type has a German title', () => {
  const states = ['detected', 'analyzed', 'proposed', 'preflight', 'waiting_approval', 'approved', 'executing',
    'verifying', 'resolved', 'rejected', 'cancelled', 'failed', 'rollback_pending', 'rolling_back', 'rolled_back',
    'escalated', 'manual_recovery_required'];
  const keys = [...states.map(s => `core_audit.self_healing.action_${s}`), 'core_audit.self_healing.manual.action',
    'core_audit.self_healing_manual.action'];
  for (const key of keys) {
    assert.equal(M.isFallbackTitle(key), false, key);
    const title = M.titleOf({ titleKey: key, text: null, source: 'core_audit', kind: 'audit_event' });
    assert.doesNotMatch(title, /^Code /, key);
  }
  assert.equal(M.titleOf({ titleKey: 'core_audit.self_healing.action_cancelled', text: null, source: 'core_audit', kind: 'audit_event' }),
    'Selbstheilung: Maßnahme abgebrochen');
});

// Layout rules behind P1-1, P1-2, P2-3 and P2-5 (measured in the browser;
// these only keep the rules from being reverted).
test('css: status bar wraps instead of clipping', () => {
  const r = rule('.status-bar');
  assert.match(r, /flex-wrap: wrap/);
  assert.match(r, /min-height: var\(--statusbar-h\)/);
  assert.doesNotMatch(r, /overflow: hidden/);
});

test('css: wiring table scrolls sideways, rows keep one width', () => {
  assert.match(rule('.wiring-table'), /overflow-x: auto/);
  assert.match(rule('.wiring-row'), /min-width: calc\(716px/);
});

test('css: detail value rules hit direct children only', () => {
  assert.doesNotMatch(CSS, /\.detail-row span:last-child/);
  assert.match(CSS, /\.detail-row > span:last-child/);
});

test('css: phone tab bar items share the width, never below a 44 px touch target', () => {
  assert.match(CSS, /\.topo-sidebar \.sidebar-item \{ flex: 1 1 0; min-width: 44px;/);
  assert.match(CSS, /\.topo-sidebar \.sidebar-nav \{[^}]*overflow-x: auto/);
});

test('css: phone device rows wrap (scoped so the later base rules do not win)', () => {
  assert.match(CSS, /\.device-list \.device-row \{ flex-wrap: wrap;/);
  assert.match(CSS, /\.device-list \.device-row__info \{ flex: 1 1 calc\(100% - 46px\); \}/);
});

test('css: heatmap legend hangs below the status bar, not at a fixed window offset', () => {
  assert.match(rule('.heatmap-legend-anchor'), /position: relative;[\s\S]*height: 0;/);
  const legend = rule('.heatmap-legend');
  assert.match(legend, /position: absolute;/);
  assert.doesNotMatch(legend, /position: fixed/);
});

test('Q4: a network that is off shows "aus", never its configured channel', () => {
  assert.equal(M.ssidNote({ ssid: 'a', band: '5 GHz', channel: 36 }), 'ch36');
  assert.equal(M.ssidNote({ ssid: 'a', band: '5 GHz', channel: 36, off: true }), 'aus');
  assert.equal(M.ssidNote({ ssid: 'a', band: '5 GHz', off: true }), 'aus');
  assert.equal(M.ssidNote({ ssid: 'a', band: '5 GHz' }), '');
});
