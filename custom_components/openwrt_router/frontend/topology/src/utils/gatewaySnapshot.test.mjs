// The panel's adapter against a real snapshot. gatewaySnapshot.json is made
// and checked by tests/test_panel_gateway_fixture.py (simulated router, real
// poll and snapshot code), so a field renamed in the backend shows up here and
// not as a silently empty value in the panel. The mock is held to it as well.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/gateway-snapshot-test/bundle.mjs');
const SNAP = JSON.parse(readFileSync(join(here, 'gatewaySnapshot.json'), 'utf8'));

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: "export { adaptSnapshot } from '../api'; export { MOCK_DATA, MOCK_GATEWAY_PORT_STATS } from '../mockData';",
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const router = () => SNAP.nodes.find(n => n.type === 'router');

test('ports keep their counters, rates and devices', () => {
  const raw = router().attributes.port_stats;
  const ports = M.adaptSnapshot(SNAP).gateway.portStats;
  assert.deepEqual(ports.map(p => p.name), raw.map(p => p.name));
  for (const [i, p] of ports.entries()) {
    assert.ok(raw[i].rx_bytes > 0 && raw[i].rx_rate > 0, 'the sample holds a value to lose');
    assert.equal(p.rxBytes, raw[i].rx_bytes);
    assert.equal(p.txBytes, raw[i].tx_bytes);
    assert.equal(p.rxRate, raw[i].rx_rate);
    assert.equal(p.txRate, raw[i].tx_rate);
    assert.equal(p.jack, raw[i].jack);
    assert.equal(p.role, raw[i].role);
    assert.equal(p.deviceCount, raw[i].device_count);
    assert.equal(p.connectedDevices.length, raw[i].connected_devices.length);
  }
});

test('router values and Wi-Fi clients arrive in the panel', () => {
  const raw = router().attributes;
  const data = M.adaptSnapshot(SNAP);
  assert.equal(data.gateway.cpuLoad, raw.cpu_load);
  assert.equal(data.gateway.memUsage, raw.mem_usage);
  assert.equal(data.gateway.firmwareVersion, raw.firmware);
  assert.equal(data.gateway.model, raw.model);
  assert.ok(data.gateway.uptime);
  assert.ok(data.gateway.ssids.length > 0);
  const node = SNAP.nodes.find(n => n.type === 'client').attributes;
  const [client] = data.clients;
  assert.equal(client.mac, node.mac);
  assert.equal(client.signal, node.signal);
  assert.equal(client.signalKnown, true);
  assert.equal(client.band, '5 GHz');
  assert.equal(client.isWifiClient, true);
  assert.equal(client.connectedSince, node.connected_since);
  assert.equal(client.connectionType, node.connection_type);
  assert.equal(client.confidence, node.confidence);
  assert.equal(client.randomMac, true);
});

test('the real CPU use is shown, the load only where it is missing', () => {
  const shown = attributes => M.adaptSnapshot({
    ...SNAP,
    nodes: SNAP.nodes.map(n => (n.type === 'router' ? { ...n, attributes: { ...n.attributes, ...attributes } } : n)),
  }).gateway.cpuLoad;
  assert.equal(shown({ cpu_usage: 4.2, cpu_load: 130 }), 4.2);
  assert.equal(shown({ cpu_usage: 0, cpu_load: 130 }), 0);
  assert.equal(shown({ cpu_usage: null, cpu_load: 13 }), 13);
  assert.equal(shown({ cpu_usage: undefined, cpu_load: 13 }), 13);
});

test('the mock uses only names the backend sends', () => {
  const known = new Set(router().attributes.port_stats.flatMap(p => Object.keys(p)));
  for (const p of M.MOCK_GATEWAY_PORT_STATS) {
    for (const key of Object.keys(p)) assert.ok(known.has(key), `mock port field ${key}`);
  }
  const real = new Set(Object.keys(M.adaptSnapshot(SNAP).clients[0]));
  for (const c of M.MOCK_DATA.clients) {
    for (const key of Object.keys(c)) assert.ok(real.has(key), `mock client field ${key}`);
  }
});
