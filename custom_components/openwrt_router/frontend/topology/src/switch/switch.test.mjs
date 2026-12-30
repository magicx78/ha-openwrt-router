// Tests of the switch graphic (switch package 6, node:test). The adapter
// (api.ts), the layout, the line layer, the card and the wiring view are
// bundled once with esbuild (already in node_modules) and rendered with
// react-dom/server. The snapshots are real mesh snapshots from
// switchFixture.json (made and checked by tests/test_switch_panel_fixture_v1540.py,
// documentation addresses only).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  CONFIRMED_TEXT,
  LED_GLYPH,
  LED_TEXT,
  PROVENANCE_TEXT,
  adaptConflicts,
  conflictText,
  deviceLabel,
  fdbPortTexts,
  portAssignments,
  portDeviceParts,
  hintText,
  provenanceText,
  edgeProvenance,
  ledState,
  portMarks,
  portNumber,
  speedShort,
  speedText,
  switchEdgeStyle,
  switchPortText,
  uplinkRank,
  uplinkSummary,
  portExtras,
  UPLINK_UNKNOWN,
} from './switchModel.ts';
import { contrast, rgba, ratio, over } from '../brand/brandColors.mjs';
import { rules } from '../brand/textContrast.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '../..');
const outFile = join(root, 'node_modules/.cache/switch-test/bundle.mjs');
const F = JSON.parse(readFileSync(join(here, 'switchFixture.json'), 'utf8'));
const CSS = readFileSync(join(here, '../topology.css'), 'utf8');

const GW = '02:00:00:00:00:01';
const AP1 = '02:00:00:00:00:02';
const AP2 = '02:00:00:00:00:03';
const AP3 = '02:00:00:00:00:04';
const SW = 'switch:managed:switch_entry_1';
const INFERRED = `switch:${GW}:lan2`;

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { adaptSnapshot } from '../api';",
        "export { computeEdgesFromBounds, computeHoverContext } from '../layout';",
        "export { ConnectionLayer } from '../components/ConnectionLayer';",
        "export { WiringView } from '../components/WiringView';",
        "export { SwitchNodeCard } from './SwitchNodeCard';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const adapt = name => M.adaptSnapshot(structuredClone(F[name]));
const managed = data => data.switchNodes.find(s => s.managed);
const ap = (data, id) => data.accessPoints.find(a => a.id === id);

/** Every node gets a box: switches in a row under the gateway, APs below. */
function boundsFor(data) {
  const b = new Map();
  b.set('internet', { cx: 400, cy: 20, w: 60, h: 40 });
  b.set(data.gateway.id, { cx: 400, cy: 120, w: 200, h: 80 });
  data.switchNodes.forEach((s, i) => b.set(s.id, { cx: 200 + 300 * i, cy: 300, w: 300, h: 140 }));
  data.accessPoints.forEach((a, i) => b.set(a.id, { cx: 100 + 200 * i, cy: 520, w: 180, h: 90 }));
  return b;
}
const edgesOf = data => M.computeEdgesFromBounds(data, boundsFor(data));
const html = el => renderToStaticMarkup(el);
const card = (data, sw) => html(React.createElement(M.SwitchNodeCard, {
  sw, gatewayId: data.gateway.id, accessPoints: data.accessPoints,
  routerName: id => (id === data.gateway.id ? data.gateway.name : ap(data, id)?.name ?? id),
}));

// ── Pure model ─────────────────────────────────────────────────────────────

test('provenance: the contract values pass, anything else is the weakest kind', () => {
  for (const p of ['observed', 'configured', 'inferred']) assert.equal(edgeProvenance({ attributes: { provenance: p } }), p);
  assert.equal(edgeProvenance({ attributes: {} }), 'inferred');
  assert.equal(edgeProvenance({ attributes: { provenance: 'measured' } }), 'inferred');
  assert.equal(edgeProvenance({ inferred: false }), 'inferred', 'no provenance is never "gemessen"');
  assert.deepEqual(PROVENANCE_TEXT, { observed: 'gemessen', configured: 'eingetragen', inferred: 'vermutet' });
});

test('conflicts: only entries with a reason, an empty list is "none"', () => {
  assert.equal(adaptConflicts(null), undefined);
  assert.equal(adaptConflicts([]), undefined);
  assert.deepEqual(adaptConflicts([{ reason: 'speed_mismatch' }, { x: 1 }, 'a']), [{ reason: 'speed_mismatch' }]);
});

test('every conflict reason of contract 7.4 has its own German text', () => {
  const samples = [
    { reason: 'port_down_router_online', if_index: 6 },
    { reason: 'speed_mismatch', switch_mbps: 100, router_mbps: 1000, router_port: 'wan' },
    { reason: 'gateway_port_differs', observed: ['lan2'], configured: 'lan3' },
    { reason: 'replaces_observed_uplink', detection_method: 'lldp', gateway_port: 'lan4' },
    { reason: 'router_has_other_uplink', edge_id: 'x' },
  ];
  const texts = samples.map(conflictText);
  assert.equal(new Set(texts).size, samples.length);
  for (const t of texts) assert.doesNotMatch(t, /^Widerspruch: /);
  assert.match(texts[0], /Port 6/);
  assert.match(texts[1], /100 Mbit\/s.*1000 Mbit\/s.*wan/);
  assert.match(texts[2], /lan3.*lan2/);
  assert.equal(conflictText({ reason: 'new_reason' }), 'Widerspruch: new_reason');
});

test('LED state: link, no link, switched off, unknown — never a guess', () => {
  const port = over => ({ ifIndex: 1, name: null, alias: null, operUp: null, adminUp: null, speedMbps: null, rxBps: null, txBps: null, routers: [], ...over });
  assert.equal(ledState(port({ operUp: true, adminUp: true }), true), 'up');
  assert.equal(ledState(port({ operUp: false, adminUp: true }), true), 'down');
  assert.equal(ledState(port({ operUp: false, adminUp: false }), true), 'off');
  assert.equal(ledState(port({}), true), 'unknown');
  assert.equal(ledState(port({ operUp: true, adminUp: true }), false), 'unknown', 'unreachable switch');
  // each state has its own word; the unlit ones also a glyph or a distinct outline
  assert.equal(new Set(Object.values(LED_TEXT)).size, 4);
  assert.equal(LED_GLYPH.off, '×');
  assert.equal(LED_GLYPH.unknown, '?');
});

test('port number and speed texts', () => {
  const p = (name, ifIndex = 9) => ({ ifIndex, name });
  assert.equal(portNumber(p('port 7: Gigabit Copper')), 7);
  assert.equal(portNumber(p('GigabitEthernet1/0/3')), 9);
  assert.equal(portNumber(p(null, 52)), 52);
  assert.equal(speedText(1000), '1 Gbit/s');
  assert.equal(speedText(2500), '2,5 Gbit/s');
  assert.equal(speedText(100), '100 Mbit/s');
  assert.equal(speedText(0), null, '0 is unknown, never "0 Mbit/s"');
  assert.equal(speedText(null), null);
  assert.equal(speedShort(1000), '1G');
  assert.equal(speedShort(100), '100M');
  assert.equal(speedShort(null), '');
  assert.equal(switchPortText(5), 'Port 5');
  assert.equal(switchPortText(null), 'Port ?');
});

test('line styles: solid = gemessen, badge = eingetragen, dashed "?" = vermutet, marker = conflict', () => {
  assert.deepEqual(switchEdgeStyle('observed', null), { provenance: 'observed', dashed: false, badge: null, conflict: false });
  assert.deepEqual(switchEdgeStyle('configured', null), { provenance: 'configured', dashed: false, badge: 'eingetragen', conflict: false });
  assert.deepEqual(switchEdgeStyle('inferred', null), { provenance: 'inferred', dashed: true, badge: '?', conflict: false });
  assert.equal(switchEdgeStyle('observed', [{ reason: 'x' }]).conflict, true);
  assert.equal(switchEdgeStyle(undefined, undefined).dashed, true);
  // derived from both MAC tables: a line of its own, never for measured or entered links
  assert.deepEqual(switchEdgeStyle('inferred', null, undefined, true),
    { provenance: 'inferred', dashed: false, derived: true, badge: 'abgeleitet', conflict: false });
  assert.equal(switchEdgeStyle('observed', null, false, true).derived, undefined);
});

test('uplink rank: on a managed switch entered > measured > everything else', () => {
  const ids = new Set([SW]);
  assert.equal(uplinkRank({ from: SW, attributes: { provenance: 'configured' } }, ids), 2);
  assert.equal(uplinkRank({ from: SW, attributes: { provenance: 'observed' } }, ids), 1);
  assert.equal(uplinkRank({ from: SW, attributes: { provenance: 'inferred' } }, ids), 0);
  assert.equal(uplinkRank({ from: INFERRED, attributes: { provenance: 'configured' } }, ids), 0);
  assert.equal(uplinkRank({ from: INFERRED, attributes: { provenance: 'observed' } }, ids), 0);
  assert.equal(uplinkRank({ from: GW, attributes: {} }, ids), 0);
});

// ── 1.57.0: port assignment from the switch's MAC table ─────────────────────

test('MAC table: every new conflict and hint has its own German text', () => {
  for (const c of [
    { reason: 'uplink_port_differs', observed: 1, configured: 2 },
    { reason: 'fdb_port_differs', observed: 4, configured: 3 },
    { reason: 'fdb_seen_at_uplink', uplink: 2 },
  ]) {
    const t = conflictText(c);
    assert.doesNotMatch(t, /^Widerspruch:/, c.reason);
    assert.doesNotMatch(t, /\?/, `${c.reason}: no unknown field`);
  }
  assert.equal(conflictText({ reason: 'fdb_port_differs', observed: 4, configured: 3 }),
    'Eingetragen Port 3, laut MAC-Tabelle hinter Port 4');
  const name = id => (id === AP1 ? 'aP1' : id);
  for (const h of [
    { reason: 'uplink_ambiguous', if_indexes: [2, 6] },
    { reason: 'router_ambiguous', router: AP1, if_indexes: [2, 7] },
    { reason: 'router_ambiguous', router: AP1 },
    { reason: 'shared_port', if_index: 6, routers: [AP1, AP3] },
  ]) {
    const t = hintText(h, name);
    assert.doesNotMatch(t, /^Hinweis:/, h.reason);
    assert.doesNotMatch(t, /\?/, `${h.reason}: no unknown field`);
  }
  assert.match(hintText({ reason: 'router_ambiguous', router: AP1 }, name), /^aP1 an zwei Switches/);
});

test('MAC table: a confirmed entry is worded "gemessen, bestätigt Eintragung"', () => {
  assert.equal(CONFIRMED_TEXT, 'gemessen, bestätigt Eintragung');
  assert.equal(provenanceText('observed', true), CONFIRMED_TEXT);
  assert.equal(provenanceText('observed', false), 'gemessen');
  assert.equal(provenanceText('configured', true), 'eingetragen', 'only a measured line confirms');
  assert.deepEqual(switchEdgeStyle('observed', null, true),
    { provenance: 'observed', dashed: false, badge: CONFIRMED_TEXT, conflict: false });
  assert.equal(switchEdgeStyle('configured', null, true).badge, 'eingetragen');
});

test('MAC table: older snapshots carry no new port fields', () => {
  for (const name of ['anchored', 'conflict', 'unreachable', 'unanchored', 'configured_gateway']) {
    const sw = managed(adapt(name));
    assert.equal(sw.hints, undefined, name);
    assert.ok(sw.ports.every(p => !('uplink' in p) && fdbPortTexts(p, x => x).length === 0), name);
    assert.ok(!('switchPortProvenance' in (sw.uplink ?? {})), name);
  }
});

test('fdb_direct: AP1 confirmed, AP2 measured on port 4, devices listed at their port', () => {
  const d = adapt('fdb_direct');
  const sw = managed(d);
  assert.equal(sw.fdbStatus, 'ok');
  assert.deepEqual(sw.hints, []);
  assert.equal(sw.uplink.switchPortProvenance, 'configured');
  const a1 = ap(d, AP1), a2 = ap(d, AP2);
  assert.equal(a1.uplinkTo, SW);
  assert.equal(a1.uplinkProvenance, 'observed');
  assert.equal(a1.uplinkConfirmed, true);
  assert.equal(a1.switchPort, 2);
  assert.equal(a2.uplinkTo, SW);
  assert.equal(a2.uplinkProvenance, 'observed');
  assert.equal(a2.uplinkConfirmed, undefined);
  assert.equal(a2.switchPort, 4);
  const ports = new Map(sw.ports.map(p => [p.ifIndex, p]));
  assert.equal(ports.get(1).uplink, true);
  assert.deepEqual(ports.get(4).routersObserved, [AP2]);
  assert.deepEqual(ports.get(3).clients, ['client:02:00:00:00:aa:01']);
  assert.equal(ports.get(3).unknownMacCount, 2);
  assert.equal(ports.get(1).unknownMacCount, null);
  const marks = portMarks(sw, GW, d.accessPoints);
  assert.equal(marks.get(1).gateway, true);
  assert.deepEqual(marks.get(4).routers, [AP2], 'a measured router is marked ▼ too');

  const out = html(React.createElement('svg', null, React.createElement(M.ConnectionLayer, {
    edges: edgesOf(d), highlightedEdges: new Set(), dimmedEdges: new Set(),
  })));
  assert.match(out, />PORT 2 · gemessen, bestätigt Eintragung</);
  assert.match(out, />PORT 4 · gemessen</);
  const c = card(d, generic(sw));
  assert.match(c, /aria-label="Port 4 · Link[^"]*gemessen: Router [^"]+"/);
  // 1.57.2: the wired NAS (DHCP lease) and the phone by name, one MAC left.
  assert.match(c, /aria-label="Port 3 · Link[^"]*Geräte: nas \(192\.0\.2\.50\), phone \(192\.0\.2\.51\) · weitere MACs: 1"/);
  assert.match(c, /aria-label="Port 1 · Link[^"]*Uplink \(Richtung Gateway\)/);
  assert.doesNotMatch(c, /switch-card__hints/, 'nothing to hint');
});

test('port assignment (1.57.2): devices by name, rest counted, uplink first', () => {
  const d = adapt('fdb_direct');
  const sw = managed(d);
  const ports = new Map(sw.ports.map(p => [p.ifIndex, p]));
  assert.deepEqual(ports.get(3).devices, [
    { name: 'nas', ip: '192.0.2.50' },
    { name: 'phone', ip: '192.0.2.51', client: 'client:02:00:00:00:aa:01' },
  ]);
  assert.deepEqual(ports.get(1).devices, []);
  assert.deepEqual(portDeviceParts(ports.get(3)), {
    named: ['nas (192.0.2.50)', 'phone (192.0.2.51)'], otherClients: 0, otherMacs: 1,
  });
  const name = id => (id === d.gateway.id ? d.gateway.name : ap(d, id)?.name ?? id);
  const rows = portAssignments(sw, d.gateway.id, name);
  assert.deepEqual(rows.map(r => r.port), [1, 2, 3, 4], 'empty ports are left out');
  assert.equal(rows[0].uplink, true);
  assert.deepEqual(rows[0].items, []);
  assert.match(rows[1].items[0], /^Router .+ \(eingetragen\)$/);
  assert.deepEqual(rows[2].items, ['nas (192.0.2.50)', 'phone (192.0.2.51)', '1 MAC ohne Namen']);
  assert.match(rows[3].items[0], /^Router .+ \(gemessen\)$/);
  const c = card(d, sw);
  assert.match(c, /Port-Belegung/);
  assert.match(c, /class="sw-assign sw-assign--uplink"/);
  assert.match(c, />nas \(192\.0\.2\.50\) · phone \(192\.0\.2\.51\) · 1 MAC ohne Namen</);
  assert.match(c, />Uplink \(Richtung Gateway\)</);
});

test('port assignment: labels, odd rows and older snapshots', () => {
  assert.equal(deviceLabel({ name: 'nas', ip: '10.0.0.2' }), 'nas (10.0.0.2)');
  assert.equal(deviceLabel({ name: 'nas', ip: null }), 'nas');
  assert.equal(deviceLabel({ name: null, ip: '10.0.0.9' }), '10.0.0.9');
  assert.equal(deviceLabel({ name: null, ip: '10.0.0.9', vendor: 'Sonos' }), 'Sonos (10.0.0.9)');
  assert.equal(deviceLabel({ name: null, ip: null, vendor: 'Sonos' }), 'Sonos');
  const raw = structuredClone(F.fdb_direct);
  const node = raw.nodes.find(n => n.managed);
  const p3 = node.attributes.ports.find(p => p.if_index === 3);
  p3.devices = [{ name: '', ip: null }, 'x', { name: 'tv', ip: 7 }, null];
  const sw = M.adaptSnapshot(raw).switchNodes.find(s => s.managed);
  assert.deepEqual(sw.ports.find(p => p.ifIndex === 3).devices, [{ name: 'tv', ip: null }]);
  // 1.57.0/1.57.1 snapshots have no `devices`: counts as before.
  delete p3.devices;
  const old = M.adaptSnapshot(raw).switchNodes.find(s => s.managed).ports.find(p => p.ifIndex === 3);
  assert.deepEqual(fdbPortTexts(old, x => x), ['Geräte: 1', 'weitere MACs: 2']);
  // No MAC table at all: only entered routers and the uplink are listed.
  const anchored = managed(adapt('anchored'));
  const rows = portAssignments(anchored, GW, x => x);
  assert.ok(rows.every(r => r.uplink || r.items.every(t => t.includes('eingetragen'))));
});

test('fdb_uplink_only: the owner\'s case — no measured router line, guessed lines contradicted', () => {
  const d = adapt('fdb_uplink_only');
  const sw = managed(d);
  assert.equal(uplinkSummary(sw), 'hinter LAN2 · gemessen · Switch-Port 1 (gemessen)');
  for (const a of d.accessPoints) assert.notEqual(a.uplinkProvenance, 'observed', a.id);
  assert.deepEqual(ap(d, AP1).uplinkConflict.map(c => c.reason), ['fdb_seen_at_uplink']);
  const marks = portMarks(sw, GW, d.accessPoints);
  assert.equal(marks.get(1).gateway, true);
  assert.deepEqual(marks.get(1).routers, []);
  const c = card(d, generic(sw));
  assert.match(c, /Laut MAC-Tabelle steht der Router am Uplink-Port 1, also vor dem Switch/);
});

test('fdb_conflict: entered uplink and ports stay, the MAC table contradicts in words', () => {
  const d = adapt('fdb_conflict');
  const sw = managed(d);
  assert.equal(sw.uplink.switchPort, 2);
  assert.equal(sw.uplink.switchPortProvenance, 'configured');
  assert.ok(sw.uplink.conflict.some(c => c.reason === 'uplink_port_differs'));
  assert.equal(ap(d, AP1).uplinkProvenance, 'configured');
  assert.equal(ap(d, AP1).switchPort, 3);
  assert.ok(ap(d, AP1).uplinkConflict.some(c => c.reason === 'fdb_port_differs'));
  assert.ok(ap(d, AP3).uplinkConflict.some(c => c.reason === 'fdb_seen_at_uplink'));
  const texts = card(d, generic(sw));
  assert.match(texts, /Widersprüche – Port antippen für Details/);
  const all = [...(sw.uplink.conflict ?? []), ...d.accessPoints.flatMap(a => a.uplinkConflict ?? [])].map(conflictText);
  assert.ok(all.includes('Uplink-Port eingetragen 2, laut MAC-Tabelle 1'), all.join('\n'));
  assert.ok(all.includes('Eingetragen Port 3, laut MAC-Tabelle hinter Port 4'), all.join('\n'));
});

// ── Adapter on real snapshots ──────────────────────────────────────────────

test('anchored: managed switch with 24 ports, observed uplink, AP1 entered, AP2 guessed', () => {
  const d = adapt('anchored');
  assert.deepEqual(d.switchNodes.map(s => s.id), [SW], 'the managed switch replaced the inferred one');
  const sw = managed(d);
  assert.equal(sw.label, 'TL-SG3424');
  assert.equal(sw.model, 'TL-SG3424');
  assert.equal(sw.host, '192.0.2.10');
  assert.equal(sw.reachable, true);
  assert.equal(sw.ports.length, 24);
  assert.deepEqual(sw.ports.map(p => p.ifIndex), Array.from({ length: 24 }, (_, i) => i + 1));
  assert.deepEqual(sw.uplink, { gatewayPort: 'lan2', switchPort: 1, provenance: 'observed', detectionMethod: 'fdb', conflict: null });
  assert.equal(uplinkSummary(sw), 'hinter LAN2 · gemessen · Switch-Port 1');
  assert.deepEqual(sw.ports.filter(p => p.operUp).map(p => p.ifIndex), [1, 2, 3, 4]);
  assert.equal(sw.ports[2].speedMbps, 100);
  assert.equal(sw.ports[5].speedMbps, null, 'a down port has no speed');

  const a1 = ap(d, AP1), a2 = ap(d, AP2), a3 = ap(d, AP3);
  assert.equal(a1.uplinkTo, SW);
  assert.equal(a1.uplinkProvenance, 'configured');
  assert.equal(a1.switchPort, 2);
  assert.equal(a2.uplinkTo, SW);
  assert.equal(a2.uplinkProvenance, 'inferred');
  assert.equal(a2.switchPort, null);
  assert.equal(a3.uplinkTo, GW, 'the LLDP AP stays on the gateway');
  assert.equal(a3.uplinkType, 'router_uplink');
  assert.equal(a3.uplinkProvenance, undefined);

  const marks = portMarks(sw, GW, d.accessPoints);
  assert.equal(marks.get(1).gateway, true);
  assert.deepEqual(marks.get(2).routers, [AP1]);
  assert.deepEqual(marks.get(3), { gateway: false, routers: [], conflicts: [] });
});

test('conflict: the owner entry wins regardless of edge order, conflicts reach APs and ports', () => {
  const d = adapt('conflict');
  const rev = structuredClone(F.conflict);
  rev.edges.reverse();
  const r = M.adaptSnapshot(rev);
  for (const x of [d, r]) {
    const a3 = ap(x, AP3);
    assert.equal(a3.uplinkTo, SW, 'configured switch edge wins over the LLDP edge');
    assert.equal(a3.uplinkProvenance, 'configured');
    assert.equal(a3.switchPort, 3);
    assert.deepEqual(a3.uplinkConflict.map(c => c.reason), ['replaces_observed_uplink', 'speed_mismatch']);
  }
  const sw = managed(d);
  assert.deepEqual(sw.uplink.conflict.map(c => c.reason), ['gateway_port_differs']);
  assert.deepEqual(ap(d, AP1).uplinkConflict, [{ reason: 'port_down_router_online', if_index: 6 }]);
  const marks = portMarks(sw, GW, d.accessPoints);
  assert.deepEqual(marks.get(6).conflicts.map(c => c.reason), ['port_down_router_online']);
  assert.deepEqual(marks.get(1).conflicts.map(c => c.reason), ['gateway_port_differs']);
  assert.equal(marks.get(3).conflicts.length, 2);
});

test('unreachable: the node stays, every port value is unknown', () => {
  const sw = managed(adapt('unreachable'));
  assert.equal(sw.reachable, false);
  assert.equal(sw.ports.length, 24);
  for (const p of sw.ports) {
    assert.equal(p.operUp, null);
    assert.equal(p.speedMbps, null);
    assert.equal(ledState(p, sw.reachable), 'unknown');
  }
  assert.equal(sw.uplink.switchPort, null);
});

test('unanchored: no gateway edge → "Anschluss unbekannt", no line up, AP line still drawn', () => {
  const d = adapt('unanchored');
  assert.deepEqual(d.switchNodes.map(s => s.id).sort(), [INFERRED, SW].sort());
  const sw = managed(d);
  assert.equal(sw.uplink, undefined);
  assert.equal(uplinkSummary(sw), 'Anschluss unbekannt');
  const edges = edgesOf(d);
  assert.ok(!edges.some(e => e.id === `edge-gw-${SW}`));
  const toAp1 = edges.find(e => e.id === `edge-${SW}-${AP1}`);
  assert.equal(toAp1.kind, 'switch-uplink');
  assert.equal(toAp1.provenance, 'configured');
  assert.equal(toAp1.switchPort, 2);
  // the inferred switch keeps its own dashed lines
  const inf = d.switchNodes.find(s => s.id === INFERRED);
  assert.equal(inf.managed, false);
  assert.equal(inf.uplink.provenance, 'inferred');
  assert.equal(edges.find(e => e.id === `edge-gw-${INFERRED}`).provenance, 'inferred');
});

test('configured gateway: the owner entry is drawn as "eingetragen" with its contradiction', () => {
  const sw = managed(adapt('configured_gateway'));
  assert.equal(sw.uplink.provenance, 'configured');
  assert.equal(sw.uplink.gatewayPort, 'lan3');
  assert.equal(sw.uplink.detectionMethod, 'manual');
  assert.deepEqual(sw.uplink.conflict.map(c => c.reason), ['speed_mismatch']);
  assert.equal(uplinkSummary(sw), 'hinter LAN3 · eingetragen · Switch-Port 1');
});

test('inferred only (no switch entry): today\'s inferred switch, now with dashed lines', () => {
  const d = adapt('inferred_only');
  assert.equal(d.switchNodes.length, 1);
  const sw = d.switchNodes[0];
  assert.equal(sw.managed, false);
  assert.equal(sw.ports, undefined);
  assert.equal(sw.gatewayPort, 'lan2');
  assert.equal(sw.apCount, 2);
  const edges = edgesOf(d);
  for (const id of [AP1, AP2]) {
    const e = edges.find(x => x.targetId === id);
    assert.equal(e.kind, 'switch-uplink');
    assert.equal(e.sourceId, INFERRED);
    assert.equal(switchEdgeStyle(e.provenance, e.conflict).dashed, true);
  }
});

// ── Layout and lines ───────────────────────────────────────────────────────

test('layout: gateway → switch → AP lines start at the switch box, ids keep the hover scheme', () => {
  const d = adapt('anchored');
  const b = boundsFor(d);
  const edges = M.computeEdgesFromBounds(d, b);
  const up = edges.find(e => e.id === `edge-gw-${SW}`);
  assert.equal(up.kind, 'switch-uplink');
  assert.equal(up.gatewayPort, 'lan2');
  assert.equal(up.switchPort, 1);
  assert.equal(up.provenance, 'observed');
  const swB = b.get(SW);
  assert.match(up.path, new RegExp(` ${swB.cx} ${swB.cy - swB.h / 2}$`), 'ends at the top of the switch');
  const down = edges.find(e => e.id === `edge-${SW}-${AP1}`);
  assert.match(down.path, new RegExp(`^M ${swB.cx} ${swB.cy + swB.h / 2} `), 'starts at the bottom of the switch');
  assert.equal(edges.filter(e => e.kind === 'switch-uplink').length, 3);
  assert.equal(edges.find(e => e.targetId === AP3).kind, 'router-uplink');

  const h = M.computeHoverContext(AP1, d, edges);
  assert.ok(h.highlightedEdges.has(`edge-${SW}-${AP1}`));
  assert.ok(h.highlightedEdges.has(`edge-gw-${SW}`));
  assert.ok(h.highlightedEdges.has('edge-internet-gw'));
  assert.ok(!h.dimmedNodes.has(SW));
  assert.ok(h.dimmedNodes.has(AP3));
  const hs = M.computeHoverContext(SW, d, edges);
  assert.ok(hs.highlightedEdges.has(`edge-${SW}-${AP2}`));
  assert.ok(!hs.dimmedNodes.has(AP1) && !hs.dimmedNodes.has(AP2));
  assert.ok(hs.dimmedNodes.has(AP3));
});

test('lines render all four styles: solid, "eingetragen", dashed "?", conflict marker with text', () => {
  const d = adapt('conflict');
  const edges = edgesOf(d);
  const out = html(React.createElement('svg', null, React.createElement(M.ConnectionLayer, {
    edges, highlightedEdges: new Set(), dimmedEdges: new Set(),
  })));
  assert.match(out, /edge-switch--observed/);
  assert.match(out, /edge-switch--configured/);
  assert.match(out, /edge-switch--inferred/);
  assert.match(out, /edge-switch-line edge-switch-line--dashed/);
  assert.match(out, />PORT 3 · eingetragen</);
  assert.match(out, /edge-switch-badge--inferred[^>]*>PORT \? · \?</);
  assert.match(out, /edge-switch--conflict/);
  assert.match(out, /<title>Eingetragen lan3, gemessen lan2<\/title>/);
  assert.match(out, />LAN2</, 'gateway port badge');
  assert.match(out, />PORT 1</, 'switch port badge');
  // the observed line itself has no provenance badge, only its port badges
  const observed = out.split('<g').find(g => g.includes('edge-switch--observed'));
  assert.doesNotMatch(observed, /edge-switch-badge/);
});

// ── Card and wiring view ───────────────────────────────────────────────────

// The port grid is the picture of every model without its own drawing.
const generic = sw => ({ ...sw, model: 'Test' });

test('card: 24 port buttons, two rows, LED state in class and words, marks for gateway/router', () => {
  const d = adapt('anchored');
  const out = card(d, generic(managed(d)));
  const buttons = out.match(/<button[^>]*class="sw-port [^"]*"/g);
  assert.equal(buttons.length, 24);
  assert.equal((out.match(/sw-port--up/g) ?? []).length, 4);
  assert.equal((out.match(/sw-port--down/g) ?? []).length, 20);
  assert.equal((out.match(/sw-port--top/g) ?? []).length, 12);
  assert.equal((out.match(/sw-port--bottom/g) ?? []).length, 12);
  assert.equal((out.match(/sw-port--block/g) ?? []).length, 2, 'ports 13/14 start the second block');
  assert.match(out, /aria-label="Port 2 · Link · 1 Gbit\/s · RX 1 kbit\/s · TX 2 kbit\/s · Router: [^"]+ \(eingetragen\)"/);
  assert.match(out, /aria-label="Port 1 · Link · 1 Gbit\/s[^"]*Richtung Gateway"/);
  assert.match(out, /aria-label="Port 5 · kein Link"/);
  assert.match(out, /hinter LAN2 · gemessen · Switch-Port 1/);
  assert.match(out, /4\/24 Link/);
  assert.match(out, /sw-port__mark-icon--gw/);
  assert.match(out, /sw-port__mark-icon--router/);
  assert.match(out, /Geschwindigkeit 1G: 3 · 100M: 1/);
  assert.match(out, /sw-port__led sw-port__led--active/, 'traffic → activity class');
});

test('card: unreachable switch says so and shows no port as "kein Link"', () => {
  const d = adapt('unreachable');
  const out = card(d, generic(managed(d)));
  assert.match(out, /nicht erreichbar/);
  assert.match(out, /switch-card--offline/);
  assert.equal((out.match(/sw-port--unknown/g) ?? []).length, 24);
  assert.doesNotMatch(out, /aria-label="[^"]*kein Link/);
  assert.doesNotMatch(out, /sw-port__led--active/);
});

test('card: contradictions are shown in words, ports carry the "!" mark', () => {
  const d = adapt('conflict');
  const out = card(d, generic(managed(d)));
  assert.match(out, /sw-port--conflict/);
  assert.match(out, /4 Widersprüche – Port antippen für Details/);
  const single = card(adapt('configured_gateway'), generic(managed(adapt('configured_gateway'))));
  assert.match(single, /Geschwindigkeit weicht ab: Switch 1000 Mbit\/s, Router 100 Mbit\/s \(lan3\)/);
});

test('device face: a TL-SG3424 shows its front panel with 24 jack buttons and live LEDs', () => {
  const d = adapt('anchored');
  const sw = managed(d);
  assert.equal(sw.model, 'TL-SG3424');
  const out = card(d, sw);
  assert.doesNotMatch(out, /class="sw-port /, 'no grid next to the picture');
  assert.match(out, /dev-face--sg3424/);
  const jacks = out.match(/<g class="sg-port[^"]*" role="button"/g);
  assert.equal(jacks.length, 24);
  // same words as the grid: state, speed, rates, router and gateway marks
  assert.match(out, /aria-label="Port 2 · Link · 1 Gbit\/s · RX 1 kbit\/s · TX 2 kbit\/s · Router: [^"]+ \(eingetragen\)"/);
  assert.match(out, /aria-label="Port 1 · Link · 1 Gbit\/s[^"]*Richtung Gateway"/);
  assert.match(out, /aria-label="Port 5 · kein Link"/);
  assert.match(out, /sg-mark--gw/);
  assert.match(out, /sg-mark--router/);
  // Power + System + 4 Link/Act + 3 gigabit LEDs lit; System blinks
  assert.equal((out.match(/class="dev-led[ "]/g) ?? []).length, 2 + 4 + 3);
  assert.equal((out.match(/dev-led--blink/g) ?? []).length, 1);
  assert.match(out, /4\/24 Link/);
  // own load figure: throughput from the switch's counters, never a CPU value
  assert.match(out, /Last<\/span>/);
  assert.doesNotMatch(out, /CPU \d/, 'the switch reports no CPU value');
});

test('device face: unreachable switch lights nothing and marks every jack "?"', () => {
  const d = adapt('unreachable');
  const out = card(d, managed(d));
  assert.match(out, /nicht erreichbar/);
  assert.doesNotMatch(out, /class="dev-led/);
  assert.equal((out.match(/class="sg-port__glyph"[^>]*>\?</g) ?? []).length, 24);
  assert.doesNotMatch(out, /aria-label="[^"]*kein Link/);
  assert.doesNotMatch(out, /Last<\/span>/, 'no load figure without data');
});

test('device face: contradictions mark the jack and the "!"', () => {
  const d = adapt('conflict');
  const out = card(d, managed(d));
  assert.match(out, /sg-port--conflict/);
  assert.match(out, /sg-mark--conflict/);
  assert.match(out, /4 Widersprüche – Port antippen für Details/);
});

test('device face: LED animation is CSS only and stops under prefers-reduced-motion', () => {
  assert.match(CSS, /\.dev-led--act0 \{ animation: dev-led-act/);
  assert.match(CSS, /\.dev-led--blink \{ animation: dev-led-blink/);
  const reduced = /@media \(prefers-reduced-motion: reduce\) \{\s*\.dev-led--act0, \.dev-led--act1, \.dev-led--act2, \.dev-led--blink \{ animation: none; opacity: 1; \}/;
  assert.match(CSS, reduced);
});

test('card: an inferred switch keeps the small dashed card, worded "vermutet"', () => {
  const d = adapt('inferred_only');
  const out = card(d, d.switchNodes[0]);
  assert.match(out, /class="switch-node"/);
  assert.match(out, /\? vermutet · hinter LAN2/);
  assert.doesNotMatch(out, /sw-port/);
});

test('wiring view: rows for gateway → switch and switch → AP with port and provenance', () => {
  const d = adapt('anchored');
  const out = html(React.createElement(M.WiringView, { data: d, onSelectAP: () => {} }));
  const rows = out.split('role="row"').slice(2); // head row skipped
  const text = r => r.replace(/<[^>]+>/g, '|').replace(/\|+/g, '|');
  const all = rows.map(text);
  assert.ok(all.some(r => /\|LAN2\|→\|TL-SG3424\|Port 1\|Kabel\|.*gemessen/.test(r)), all.join('\n'));
  assert.ok(all.some(r => /\|TL-SG3424\|Port 2\|→\|[^|]+\|—\|Kabel\|.*eingetragen/.test(r)), all.join('\n'));
  assert.ok(all.some(r => /\|TL-SG3424\|Port \?\|→\|[^|]+\|—\|Kabel\|.*vermutet/.test(r)), all.join('\n'));
  const un = html(React.createElement(M.WiringView, { data: adapt('unanchored'), onSelectAP: () => {} }));
  assert.match(un, /Anschluss unbekannt/);
});

// ── Brand: contrast, shapes, motion, phone width ───────────────────────────

const css = selector => rules(CSS).filter(r => r.selector === selector).map(r => r.body).join(';');
const varOf = (body, prop) => new RegExp(`(?:^|;|\\s)${prop}\\s*:\\s*[^;]*?var\\((--[\\w-]+)\\)`).exec(body)?.[1];

test('LED and mark colours are at least 3:1 on the front panel and in the jack', () => {
  const face = varOf(css('.switch-face'), 'background');
  const jack = varOf(css('.sw-port__jack'), 'background');
  assert.equal(face, '--bg2');
  assert.equal(jack, '--bg');
  const leds = {
    up: varOf(css('.sw-port--up .sw-port__led'), 'background'),
    down: varOf(css('.sw-port--down .sw-port__led'), 'border'),
    off: varOf(css('.sw-port--off .sw-port__led'), 'border'),
    unknown: varOf(css('.sw-port--unknown .sw-port__led'), 'border'),
  };
  const marks = ['--gw', '--router', '--conflict'].map(m => varOf(css(`.sw-port__mark-icon${m}`), 'color'));
  const glyph = varOf(css('.sw-port__icon'), 'color');
  for (const [name, v] of [...Object.entries(leds), ...marks.map((m, i) => [`mark${i}`, m]), ['glyph', glyph]]) {
    assert.ok(v, name);
    for (const bg of [face, jack]) assert.ok(contrast(v, bg) >= 3, `${name} ${v} on ${bg}: ${contrast(v, bg).toFixed(2)}`);
  }
  // the dimmer activity blink (opacity 0.6) of a lit LED still reads
  const acid = rgba(leds.up);
  for (const bg of [face, jack]) {
    const base = rgba(bg).slice(0, 3);
    assert.ok(ratio(over([...acid.slice(0, 3), 0.6], base), base) >= 3, `blink on ${bg}`);
  }
  // up and the unlit states never share a colour
  assert.ok(!['down', 'off', 'unknown'].some(k => leds[k] === leds.up));
});

test('MAC table hints: readable text token, at least 3:1 on the card, no motion', () => {
  const body = css('.switch-card__hints');
  const color = varOf(body, 'color');
  assert.equal(color, '--text-secondary');
  const surface = varOf(css('.node-card'), 'background');
  assert.equal(surface, '--surface');
  assert.ok(contrast(color, surface) >= 3, `${color} on ${surface}: ${contrast(color, surface).toFixed(2)}`);
  assert.doesNotMatch(body, /animation|transition/);
});

test('LED states differ by shape too: fill, solid outline, outline + ×, dashed outline + ?', () => {
  assert.match(css('.sw-port--up .sw-port__led'), /background:/);
  assert.match(css('.sw-port--down .sw-port__led'), /border: 1\.5px solid/);
  assert.match(css('.sw-port--off .sw-port__led'), /border: 1\.5px solid/);
  assert.match(css('.sw-port--unknown .sw-port__led'), /border: 1\.5px dashed/);
  assert.equal(LED_GLYPH.down, '', 'down and off are told apart by the × glyph');
  assert.notEqual(LED_GLYPH.off, LED_GLYPH.down);
});

test('motion: the activity blink is CSS only and stops under prefers-reduced-motion', () => {
  assert.match(CSS, /\.sw-port__led--active \{ animation: sw-led-activity/);
  const reduced = [...CSS.matchAll(/@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/g)].map(m => m[1]).join('\n');
  assert.match(reduced, /\.sw-port__led--active \{ animation: none; \}/);
  // switch lines are static (solid or dashed), no dash animation
  assert.doesNotMatch(css('.edge-switch-line'), /animation/);
  assert.doesNotMatch(css('.edge-switch-line--dashed'), /animation/);
});

test('phone width: a 24-port card fits 375 px minus the 16 px gutters, the face scrolls itself', () => {
  assert.match(css('.switch-card'), /max-width: calc\(100vw - 32px\)/);
  assert.match(css('.switch-face'), /overflow-x: auto/);
  assert.match(css('.switch-face'), /max-width: 100%/);
  const px = (body, prop) => Number(new RegExp(`${prop}:\\s*([\\d.]+)px`).exec(body)[1]);
  const port = px(css('.sw-port'), 'width');
  const gap = Number(/gap: \d+px (\d+)px/.exec(css('.switch-face'))[1]);
  const block = px(css('.sw-port--block'), 'margin-left');
  const facePad = Number(/padding: \d+px (\d+)px/.exec(css('.switch-face'))[1]);
  const cardPad = Number(/padding: \d+px (\d+)px/.exec(css('.switch-card'))[1]);
  const width = 12 * port + 11 * gap + block + 2 * facePad + 2 + 2 * cardPad + 2;
  assert.ok(width <= 375 - 32, `card ${width}px`);
  // touch target: 22 px wide + 2 px gap = 24 px pitch (WCAG 2.5.8 spacing)
  assert.ok(port + gap >= 24);
  assert.ok(px(css('.sw-port'), 'min-height') >= 24);
});

test('phone layout (1.57.2): the tab bar starts at 480 px, so 430 px phones get it', () => {
  // Every max-width block that turns the side bar into the phone tab bar.
  const blocks = [...CSS.matchAll(/@media \(max-width: (\d+)px\) \{([\s\S]*?)\n\}/g)];
  const phone = blocks.filter(([, , body]) => /\.topo-app \{ flex-direction: column-reverse; \}/.test(body));
  assert.equal(phone.length, 1);
  assert.equal(Number(phone[0][1]), 480);
  // No phone rule is left on the old 420 px edge.
  assert.doesNotMatch(CSS, /@media \(max-width: 420px\)/);
});

test('port assignment list: readable text, touch-sized port buttons, no motion', () => {
  const surface = varOf(css('.node-card'), 'background');
  for (const sel of ['.sw-assign', '.sw-assign__port']) {
    const color = varOf(css(sel), 'color');
    assert.ok(contrast(color, surface) >= 4.5, `${sel} ${color} on ${surface}`);
  }
  const title = varOf(css('.switch-card__assign-title'), 'color');
  assert.ok(contrast(title, surface) >= 3, `title ${title}`);
  assert.match(css('.sw-assign__port'), /min-height: 24px/);
  for (const sel of ['.sw-assign', '.sw-assign__port', '.switch-card__assign-list']) {
    assert.doesNotMatch(css(sel), /animation|transition/, sel);
  }
});

// ── 1.59.2 (P3-13): head and port text with a measured uplink port ──────────

test('P3-13: head names the measured uplink port when the gateway port is unknown', () => {
  const port = (ifIndex, o = {}) => ({ ifIndex, name: `port ${ifIndex}: Gigabit Copper`, routers: [], ...o });
  const sw = { id: 'sw', label: 'Switch', managed: true, ports: [port(1), port(2, { uplink: true }), port(3, { uplink: false })] };
  assert.equal(uplinkSummary(sw), 'Uplink an Switch-Port 2 (gemessen) · Gateway-Port unbekannt');
  assert.equal(uplinkSummary({ ...sw, ports: [port(1), port(2)] }), UPLINK_UNKNOWN);
  assert.equal(UPLINK_UNKNOWN, 'Anschluss unbekannt');
  // an uplink edge without gateway port but with the switch port entered
  assert.equal(
    uplinkSummary({ ...sw, ports: [port(1), port(2)], uplink: { gatewayPort: null, provenance: 'configured', switchPort: 1 } }),
    'Uplink an Switch-Port 1 · Gateway-Port unbekannt',
  );
});

test('P3-13: "Richtung Gateway" only once in a port text', () => {
  const mark = { gateway: true, routers: [], conflicts: [] };
  assert.deepEqual(portExtras({ ifIndex: 2, routers: [], uplink: true }, mark), [], 'MAC table already says "Uplink (Richtung Gateway)"');
  assert.deepEqual(portExtras({ ifIndex: 2, routers: [] }, mark), ['Richtung Gateway']);
  assert.deepEqual(portExtras({ ifIndex: 2, routers: [] }, { ...mark, gateway: false, conflicts: [{}, {}] }), ['2 Widerspruch']);
  assert.deepEqual(portExtras({ ifIndex: 2, routers: [] }, undefined), []);
});
