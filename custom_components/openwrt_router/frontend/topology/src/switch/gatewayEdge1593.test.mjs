// 1.59.3: the managed switch's gateway line derived from both MAC tables.
// The snapshot follows what the backend (topology_switch.py) makes of the
// owner's case (tests/switch_gateway_case.py, anonymised): the switch never
// shows up in the gateway's tables itself, the nine devices behind it stand
// on gateway lan3, its MAC table puts the gateway at port 2.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { conflictText, hintText, uplinkSummary, UPLINK_UNKNOWN } from './switchModel.ts';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/gateway-edge-1593-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { adaptSnapshot } from '../api';",
        "export { isDerivedUplink } from './switchModel';",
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

const SID = 'switch:managed:sw1';
const ports = Array.from({ length: 24 }, (_, i) => ({
  if_index: i + 1, name: `port ${i + 1}: Gigabit Copper`, alias: null,
  oper_up: [2, 4, 8, 9, 10, 11, 14].includes(i + 1), admin_up: true, speed_mbps: 1000,
  rx_bps: 0, tx_bps: 0, routers: [], uplink: i + 1 === 2, clients: [], unknown_mac_count: 0,
  routers_observed: [], devices: [],
}));

function snapshot({ edge = true, hints = [] } = {}) {
  const uplink = edge
    ? { gateway_port: 'lan3', switch_port: 2, provenance: 'inferred', conflict: null }
    : null;
  return {
    generated_at: '2026-12-06T13:21:00Z',
    nodes: [
      { id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: { node_status: 'online' } },
      { id: 'ap-c', label: 'ap-c', type: 'router', role: 'ap', attributes: { node_status: 'online' } },
      {
        id: SID, type: 'switch', label: 'TL-SG3424', managed: true, inferred: false,
        attributes: {
          entry_id: 'sw1', host: '192.0.2.10', model: 'TL-SG3424', reachable: true, node_status: 'online',
          gateway_port: edge ? 'lan3' : null, uplink, ap_count: 0, ports,
          uplink_if_index: 2, uplink_provenance: 'observed', fdb_status: 'ok', hints,
        },
      },
    ],
    edges: [
      {
        id: 'gw--uplink--ap-c', from: 'gw', to: 'ap-c', relationship: 'lan_uplink', inferred: false,
        attributes: { link_type: 'lan', detection_method: 'arp_port', gateway_port: 'lan1', ap_port: 'wan' },
      },
      ...(edge ? [{
        id: `gw--switch--${SID}`, from: 'gw', to: SID, relationship: 'lan_uplink', inferred: true,
        inference_reason: 'behind_managed_switch',
        attributes: {
          link_type: 'lan', detection_method: 'switch_fdb_devices', provenance: 'inferred',
          switch_port: 2, gateway_port: 'lan3', ap_port: null, conflict: null,
          switch_port_provenance: 'observed', evidence_mac_count: 9,
        },
      }] : []),
    ],
    clients: [],
  };
}

const switchOf = (data) => data.switchNodes.find((s) => s.id === SID);

test('derived gateway line: the head names LAN3 and port 2, "abgeleitet", not "vermutet"', () => {
  const sw = switchOf(M.adaptSnapshot(snapshot()));
  assert.equal(sw.uplink.gatewayPort, 'lan3');
  assert.equal(sw.uplink.switchPort, 2);
  assert.equal(sw.uplink.detectionMethod, 'switch_fdb_devices');
  const head = uplinkSummary(sw);
  assert.equal(head, 'hinter LAN3 · abgeleitet · Switch-Port 2 (gemessen)');
  assert.doesNotMatch(head, /vermutet|unbekannt/);
  assert.equal(M.isDerivedUplink(sw.uplink), true);
});

test('entered link without a gateway port: the added port says "abgeleitet"', () => {
  const snap = snapshot();
  const edge = snap.edges.find((e) => e.to === SID);
  Object.assign(edge, { inferred: false });
  Object.assign(edge.attributes, {
    detection_method: 'manual', provenance: 'configured', gateway_port_provenance: 'inferred',
  });
  assert.match(uplinkSummary(switchOf(M.adaptSnapshot(snap))), /^hinter LAN3 \(abgeleitet\) · eingetragen/);
});

test('wiring lists gateway LAN3 -> switch port 2 as "abgeleitet"', () => {
  const data = M.adaptSnapshot(snapshot());
  const html = renderToStaticMarkup(React.createElement(M.WiringView, { data, onSelectAP: () => {} }));
  assert.match(html, /TL-SG3424 hinter LAN3 \(abgeleitet\)/);
  assert.doesNotMatch(html, /Anschluss unbekannt/);
});

test('no evidence: the switch says why instead of floating silently', () => {
  const sw = switchOf(M.adaptSnapshot(snapshot({
    edge: false, hints: [{ reason: 'gateway_port_unknown', uplink: 2, mac_count: 0 }],
  })));
  assert.equal(sw.uplink, undefined);
  assert.equal(uplinkSummary(sw), 'Uplink an Switch-Port 2 (gemessen) · Gateway-Port unbekannt');
  assert.equal(
    hintText(sw.hints[0]),
    'Gateway-Port unbekannt: weder der Switch noch Geräte dahinter stehen in den Tabellen des Gateways. Keine Linie; Port in den Switch-Optionen eintragen',
  );
  assert.match(hintText({ reason: 'gateway_port_unknown', uplink: 2, mac_count: 1 }), /nur 1 Gerät .* zu wenig als Beleg/);
  assert.notEqual(uplinkSummary({ ...sw, ports: [] }), '');
  assert.equal(uplinkSummary({ ...sw, ports: [] }), UPLINK_UNKNOWN);
});

test('ambiguous gateway port and a contradicting entry are named', () => {
  assert.equal(
    hintText({ reason: 'gateway_port_ambiguous', gateway_ports: ['lan1', 'lan3'], uplink: 2 }),
    'Geräte hinter dem Switch stehen am Gateway an mehreren Ports (LAN1, LAN3): Gateway-Port unklar, keine Linie',
  );
  assert.equal(
    conflictText({ reason: 'derived_gateway_port_differs', derived: 'lan3', configured: 'lan4' }),
    'Gateway-Port eingetragen lan4, laut MAC-Tabellen lan3',
  );
});

test('a switch behind a router or another switch says so', () => {
  assert.equal(
    hintText({ reason: 'gateway_not_direct', via: 'router', gateway_port: 'lan1', uplink: 2 }),
    'An Gateway-Port LAN1 steht auch ein Router, den der Switch am Uplink sieht: keine direkte Linie zum Gateway',
  );
  assert.equal(
    hintText({ reason: 'gateway_not_direct', via: 'switch', gateway_port: 'lan3' }),
    'Der Switch hängt hinter einem anderen Switch (Gateway-Port LAN3): keine direkte Linie zum Gateway',
  );
  assert.equal(
    hintText({ reason: 'gateway_not_direct', via: 'switch', gateway_port: 'lan3', order_unknown: true }),
    'An Gateway-Port LAN3 stehen zwei Switches, Reihenfolge unklar: keine direkte Linie zum Gateway',
  );
});
