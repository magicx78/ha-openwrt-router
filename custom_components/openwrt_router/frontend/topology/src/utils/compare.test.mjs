// "Vorher / Nachher" comparison (CompareView): both sides must hold the same
// thing. Stored snapshots list the gateway's WLAN clients (key `routers`
// before this fix, `clients` since); the live side used to list the access
// points, so every stored client showed up as removed. All values invented.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/compare-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from './compare';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent',
  });
  M = await import(pathToFileURL(outFile).href);
});

const GW = 'gw-test_192.0.2.1';
const client = (mac, extra = {}) => ({
  id: mac, mac, name: extra.hostname ?? '', hostname: extra.hostname ?? '', ip: extra.ip ?? '',
  apId: GW, isWifiClient: true, status: 'online', ...extra,
});
const data = clients => ({
  gateway: { id: GW, status: 'online' },
  accessPoints: [{ id: 'ap-a', name: 'AP A', ip: '192.0.2.3', status: 'online' }],
  clients,
});
const oldSnap = (entries, extra = {}) => ({
  ts: 1000,
  routers: entries.map(([mac, hostname, ip]) => ({ id: mac, hostname, ip, status: 'online' })),
  client_count: entries.length,
  wan_connected: true,
  ...extra,
});

test('stored snapshot against an unchanged live state: no changes', () => {
  const snap = oldSnap([['02:00:00:00:00:01', 'sensor-a', '192.0.2.10'], ['02:00:00:00:00:02', '', '192.0.2.11']]);
  const live = M.liveSnapshot(data([
    client('02:00:00:00:00:01', { hostname: 'sensor-a', ip: '192.0.2.10' }),
    client('02:00:00:00:00:02', { ip: '192.0.2.11' }),
  ]), 2000);
  assert.deepEqual(M.diffSnapshots(snap, live), []);
});

test('live side counts only WLAN clients of the gateway, like the stored snapshots', () => {
  const snap = oldSnap([['02:00:00:00:00:01', 'sensor-a', '192.0.2.10']]);
  const live = M.liveSnapshot(data([
    client('02:00:00:00:00:01', { hostname: 'sensor-a' }),
    client('02:00:00:00:00:09', { hostname: 'other-ap', apId: 'ap-a' }),
    client('02:00:00:00:00:08', { hostname: 'wired', isWifiClient: false }),
  ]), 2000);
  assert.equal(live.client_count, 1);
  assert.deepEqual(M.diffSnapshots(snap, live), []);
});

test('a client gone and a client new are reported once each', () => {
  const snap = oldSnap([['02:00:00:00:00:01', 'sensor-a', '192.0.2.10'], ['02:00:00:00:00:02', 'sensor-b', '192.0.2.11']]);
  const live = M.liveSnapshot(data([
    client('02:00:00:00:00:01', { hostname: 'sensor-a' }),
    client('02:00:00:00:00:03', { hostname: 'sensor-c', ip: '192.0.2.12' }),
  ]), 2000);
  const diffs = M.diffSnapshots(snap, live);
  const removed = diffs.filter(d => d.change === 'removed');
  const added = diffs.filter(d => d.change === 'added');
  assert.deepEqual(removed.map(d => d.label), ['sensor-b']);
  assert.deepEqual(added.map(d => d.label), ['sensor-c']);
});

test('MAC case does not matter; entries without an id are skipped', () => {
  const snap = oldSnap([['02:AA:00:00:00:01', 'sensor-a', ''], ['', '', '']]);
  const live = M.liveSnapshot(data([client('02:aa:00:00:00:01', { hostname: 'sensor-a' })]), 2000);
  assert.deepEqual(M.diffSnapshots(snap, live).filter(d => d.change !== 'changed'), []);
});

test('new snapshot format (clients) is read the same way', () => {
  const snap = { ts: 1000, clients: [{ id: '02:00:00:00:00:01', hostname: 'sensor-a', ip: '' }], client_count: 1, wan_connected: true };
  assert.equal(M.snapshotClients(snap).length, 1);
  const live = M.liveSnapshot(data([client('02:00:00:00:00:01', { hostname: 'sensor-a' })]), 2000);
  assert.deepEqual(M.diffSnapshots(snap, live), []);
});

test('label falls back to the IP, then to a neutral text', () => {
  const snap = oldSnap([['02:00:00:00:00:01', '', '192.0.2.10'], ['02:00:00:00:00:02', '', '']]);
  const live = M.liveSnapshot(data([]), 2000);
  const labels = M.diffSnapshots(snap, live).filter(d => d.change === 'removed').map(d => d.label).sort();
  assert.deepEqual(labels, ['192.0.2.10', 'Unbekanntes Gerät']);
});

test('WAN change is still reported', () => {
  const snap = oldSnap([], { wan_connected: false });
  const live = M.liveSnapshot(data([]), 2000);
  const wan = M.diffSnapshots(snap, live).find(d => d.id === '__wan__');
  assert.equal(wan.change, 'added');
});

test('live WAN state comes from the WAN, not from the router being reachable', () => {
  const snap = oldSnap([], { wan_connected: true });
  const d = data([]);
  d.gateway.wanConnected = false; // router online, WAN down
  const live = M.liveSnapshot(d, 2000);
  assert.equal(live.wan_connected, false);
  assert.equal(M.diffSnapshots(snap, live).find(x => x.id === '__wan__').change, 'removed');
});
