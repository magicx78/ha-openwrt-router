// Manufacturer instead of a bare MAC, and no guess for private addresses.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/client-name-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './clientName';",
        "export { deviceLabel } from '../components/PortStrip';",
        "export { deviceName } from '../weekly/weeklyModel';",
        "export { awayDevices } from '../cards/cardModel';",
        "export { collectAlerts } from '../useAlerts';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const PUBLIC = 'b8:27:eb:00:12:34';
const PRIVATE = '02:00:00:00:12:34';

test('manufacturer names a device without a name', () => {
  assert.equal(M.clientDisplayName({ mac: PUBLIC, hostname: PUBLIC, manufacturer: 'Raspberry Pi' }), 'Raspberry Pi …12:34');
  assert.equal(M.clientDisplayName({ mac: PUBLIC, hostname: 'nas', manufacturer: 'Raspberry Pi' }), 'nas');
  assert.equal(M.deviceLabel({ mac: PUBLIC, vendor: 'Raspberry Pi', confidence: 'low' }), 'Raspberry Pi (…12:34)');
  assert.equal(M.deviceLabel({ mac: PUBLIC, ip: '192.0.2.4', vendor: 'Raspberry Pi', confidence: 'low' }), 'Raspberry Pi (192.0.2.4)');
  assert.equal(M.deviceLabel({ mac: PUBLIC, ip: '192.0.2.4', confidence: 'low' }), '192.0.2.4');
  assert.equal(M.deviceName({ name: null, vendor: 'Sonos' }), 'Gerät von Sonos');
  assert.equal(M.deviceName({ name: null }), 'Gerät ohne Namen');
});

test('private address: said in words, never a manufacturer from the MAC', () => {
  assert.equal(M.clientVendor({ mac: PRIVATE, serverVendor: 'Falsch' }).manufacturer, undefined);
  assert.equal(M.clientVendor({ mac: PRIVATE, haManufacturer: 'Google' }).manufacturer, 'Google');
  assert.match(M.manufacturerText({ mac: PRIVATE }), /private Adresse/);
  assert.equal(M.manufacturerText({ mac: PUBLIC }), 'unbekannt');
  assert.equal(M.manufacturerText({ mac: PUBLIC, manufacturer: 'Sonos' }), 'Sonos');
});

test('a device that is away is found by its manufacturer', () => {
  const [row] = M.awayDevices({
    entities: { 'device_tracker.x': { platform: 'openwrt_router' } },
    states: { 'device_tracker.x': { state: 'not_home', attributes: { mac: PUBLIC, friendly_name: PUBLIC, vendor: 'Raspberry Pi' } } },
  }, []);
  assert.equal(row.name, 'Raspberry Pi …12:34');
  assert.equal(row.manufacturer, 'Raspberry Pi');
});

test('a manufacturer alone does not make a device a router', () => {
  const client = { id: 'c', name: 'Extender Systems …12:34', hostname: PUBLIC, ip: '', mac: PUBLIC, apId: 'gw', signal: -50, status: 'online', band: '' };
  const data = { gateway: { id: 'gw', name: 'gw', status: 'online' }, accessPoints: [], clients: [client], edges: [] };
  const ids = d => M.collectAlerts(d).map(a => a.id);
  assert.ok(!ids(data).includes('unregistered-router-c'));
  assert.ok(ids({ ...data, clients: [{ ...client, haName: 'Extender Flur' }] }).includes('unregistered-router-c'));
});
