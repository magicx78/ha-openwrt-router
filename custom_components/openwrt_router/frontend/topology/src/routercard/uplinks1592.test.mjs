// Uplinks, AP uptime and the backhaul placeholder (browser check of 1.59.1).
// The snapshot below follows the real one of 2026-12-06 (anonymised): the
// backend of 1.59.1 sent the mesh pair ap-c <-> ap-e in both directions, and
// the panel let the last edge win, so the cabled ap-c showed as "WiFi Mesh".
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/uplinks1592-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { adaptSnapshot, edgeStrength } from '../api';",
        "export { apCardModel } from './routerCardModel';",
        "export { DevicesView } from '../components/DevicesView';",
        "export { MOCK_DATA } from '../mockData';",
        "export { WiringView } from '../components/WiringView';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const router = (id, role, attrs = {}) => ({
  id, label: id, type: 'router', role,
  attributes: { model: 'Cudy WR3000 v1', host_ip: `192.0.2.${id.length}`, node_status: 'online', ...attrs },
});
const edge = (from, to, relationship, attributes) => ({
  id: `${from}--uplink--${to}`, from, to, relationship, source: 'ha-openwrt.mesh_aggregator', inferred: false, attributes,
});

// edge order exactly as the 1.59.1 backend sent it
const SNAPSHOT_1591 = {
  generated_at: '2026-12-06T08:00:00Z',
  nodes: [
    router('gw', 'gateway', { uptime: 1_000_000 }),
    router('ap-c', 'ap', { uptime: 2_708_527 }),
    router('ap-e', 'ap', { model: 'AVM FRITZ!WLAN Repeater 1750E' }),
  ],
  edges: [
    edge('gw', 'ap-c', 'lan_uplink', { link_type: 'lan', detection_method: 'arp_port', gateway_port: 'lan2', ap_port: 'wan', vlan_tags: [10, 20] }),
    edge('ap-c', 'ap-e', 'wifi_uplink', { link_type: 'wifi', detection_method: 'wifi_client_mac', signal: -65, ap_port: null, vlan_tags: [] }),
    edge('ap-e', 'ap-c', 'wifi_uplink', { link_type: 'wifi', detection_method: 'wifi_client_mac', signal: -55, ap_port: null, vlan_tags: [] }),
  ],
  clients: [],
};

const apById = (data, id) => data.accessPoints.find((a) => a.id === id);

test('a cabled AP keeps its cable when a mesh peer also lists it (was "WiFi Mesh")', () => {
  const data = M.adaptSnapshot(SNAPSHOT_1591);
  const c = apById(data, 'ap-c');
  assert.equal(c.uplinkType, 'wired');
  assert.equal(c.uplinkTo, 'gw');
  assert.equal(c.gatewayPort, 'lan2');
  assert.equal(c.backhaulSignalKnown, false);
});

test('the mesh child hangs on its parent, and the pair is no loop', () => {
  const data = M.adaptSnapshot(SNAPSHOT_1591);
  const e = apById(data, 'ap-e');
  assert.equal(e.uplinkTo, 'ap-c');
  assert.equal(e.uplinkType, 'repeater');
  assert.equal(e.backhaulSignal, -65);
  assert.notEqual(apById(data, 'ap-c').uplinkTo, 'ap-e');
});

test('the result does not depend on the edge order', () => {
  const reversed = { ...SNAPSHOT_1591, edges: [...SNAPSHOT_1591.edges].reverse() };
  const data = M.adaptSnapshot(reversed);
  assert.equal(apById(data, 'ap-c').uplinkTo, 'gw');
  assert.equal(apById(data, 'ap-e').uplinkTo, 'ap-c');
});

test('measured before derived (same order as the backend)', () => {
  const s = (relationship, detection_method) => M.edgeStrength({ relationship, attributes: { detection_method } });
  assert.ok(s('router_uplink', 'lldp') > s('lan_uplink', 'arp_port'));
  assert.ok(s('lan_uplink', 'dhcp_ip') > s('wifi_uplink', 'wifi_client_mac'));
  assert.ok(s('wifi_uplink', 'wifi_client_mac') > s('wifi_uplink', 'repeater_override(arp_port)'));
  assert.ok(s('wifi_uplink', 'sta_iface_fallback') > s('mesh_member', 'subnet_fallback'));
});

test('AP card shows the uptime from the snapshot (was always "—")', () => {
  const data = M.adaptSnapshot(SNAPSHOT_1591);
  assert.equal(M.apCardModel(apById(data, 'ap-c')).uptime, '31d 8h');
  assert.equal(M.apCardModel(apById(data, 'ap-e')).uptime, '—');
});

test('devices tab: a cabled AP shows no backhaul signal (was "-60 dBm" placeholder)', () => {
  const wiredOnly = {
    ...SNAPSHOT_1591,
    nodes: [...SNAPSHOT_1591.nodes, router('ap-w', 'ap')],
    edges: [...SNAPSHOT_1591.edges, edge('gw', 'ap-w', 'lan_uplink', { link_type: 'lan', detection_method: 'arp_port', gateway_port: 'lan1', ap_port: 'wan' })],
  };
  const data = M.adaptSnapshot(wiredOnly);
  const html = renderToStaticMarkup(React.createElement(M.DevicesView, {
    data, onSelectGateway: () => {}, onSelectAP: () => {},
  }));
  assert.doesNotMatch(html, /-60 dBm/);
  assert.match(html, /-65 dBm/);
});

test('mock shows the real cases: mesh child, AP without WAN port, empty socket', () => {
  const aps = M.MOCK_DATA.accessPoints;
  const meshChild = aps.find((a) => a.uplinkType === 'repeater' && a.uplinkTo !== M.MOCK_DATA.gateway.id);
  assert.ok(meshChild, 'an AP hanging on another AP over the mesh');
  const noWan = aps.find((a) => a.portStats?.length && !a.portStats.some((p) => p.name.startsWith('wan')));
  assert.ok(noWan, 'an AP without WAN port');
  assert.notEqual(noWan.apPort, 'wan');
  const all = [M.MOCK_DATA.gateway, ...aps].flatMap((d) => d.portStats ?? []);
  assert.ok(all.some((p) => p.jack !== false && p.up === false), 'an empty socket stays dark');
});

// review P1: an LLDP link whose direction has no evidence (backend
// direction_known: false) must not push the backed ARP uplinks aside, and the
// panel shows it as "Richtung unbekannt" instead of a guessed parent.
const UNANCHORED = {
  generated_at: '2026-12-06T08:00:00Z',
  nodes: [router('gw', 'gateway'), router('ap-p', 'ap'), router('ap-q', 'ap')],
  edges: [
    edge('ap-p', 'ap-q', 'router_uplink', {
      link_type: 'lan', detection_method: 'lldp', from_port: 'lan2', to_port: 'lan2', direction_known: false,
    }),
    edge('gw', 'ap-p', 'lan_uplink', { link_type: 'lan', detection_method: 'arp_port', gateway_port: 'lan1', ap_port: 'lan1' }),
    edge('gw', 'ap-q', 'lan_uplink', { link_type: 'lan', detection_method: 'arp_port', gateway_port: 'lan1', ap_port: 'lan1' }),
  ],
  clients: [],
};

test('a link of unknown direction does not replace a backed uplink', () => {
  const data = M.adaptSnapshot(UNANCHORED);
  assert.equal(apById(data, 'ap-q').uplinkTo, 'gw');
  assert.equal(apById(data, 'ap-q').uplinkType, 'wired');
  assert.equal(apById(data, 'ap-p').uplinkTo, 'gw');
  assert.deepEqual(data.unknownDirectionLinks.map((l) => [l.a, l.b, l.aPort, l.bPort]), [['ap-p', 'ap-q', 'lan2', 'lan2']]);
});

test('wiring lists the link as "Richtung unbekannt", without an arrow', () => {
  const data = M.adaptSnapshot(UNANCHORED);
  const html = renderToStaticMarkup(React.createElement(M.WiringView, { data, onSelectAP: () => {} }));
  assert.match(html, /Richtung unbekannt/);
  assert.match(html, /↔/);
  assert.match(html, /wiring-row--wired/);
});

test('an undirected link over Wi-Fi is not shown as cable', () => {
  const snap = structuredClone(UNANCHORED);
  snap.edges[0].attributes.link_type = 'wifi';
  const data = M.adaptSnapshot(snap);
  assert.equal(data.unknownDirectionLinks[0].wireless, true);
  const html = renderToStaticMarkup(React.createElement(M.WiringView, { data, onSelectAP: () => {} }));
  assert.match(html, /wiring-row--wifi[^"]*"[^>]*title="Verbindung gemessen/);
});
