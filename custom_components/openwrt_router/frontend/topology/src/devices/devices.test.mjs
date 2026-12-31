// Device pictures: model match, LED logic and the rendered Cudy/gateway card.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/devices-test/bundle.mjs');
const CSS = readFileSync(join(here, '../topology.css'), 'utf8');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './deviceModel';",
        "export { CudyWr3000Face } from './CudyWr3000Face';",
        "export { GatewayNode } from '../components/GatewayNode';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const gw = (over = {}) => ({
  id: 'gw', name: 'Beispiel-gateway', model: 'Cudy WR3000 v1', ip: '192.0.2.1', wanIp: '198.51.100.7',
  uptime: '1d', status: 'online', wanConnected: true,
  ssids: [{ ssid: 'a', band: '2.4 GHz' }, { ssid: 'b', band: '5 GHz' }],
  portStats: [{ name: 'wan', up: true, speed_mbps: 1000 }, { name: 'lan1', up: false, speed_mbps: null }, { name: 'lan2', up: true, speed_mbps: 1000 }],
  wanTraffic: { downstream_bps: 0, upstream_bps: 0 },
  cpuLoad: 12, memUsage: 40,
  cpuHistoryBackend: [{ ts: 1, cpu: 10, mem: 39, load5: 8 }, { ts: 2, cpu: 12, mem: 40, load5: 9 }],
  ...over,
});

test('model match: only the drawn devices get a picture', () => {
  assert.equal(M.isTlSg3424('TL-SG3424'), true);
  assert.equal(M.isTlSg3424('TP-Link TL-SG3424P'), false);
  assert.equal(M.isCudyWr3000('Cudy WR3000 v1'), true);
  assert.equal(M.isCudyWr3000('cudy,wr3000-v1'), true);
  assert.equal(M.isCudyWr3000('AVM FRITZ!Repeater 3000'), false);
});

test('Cudy LEDs: status, WAN, both bands, LAN from the gateway data', () => {
  assert.deepEqual(M.cudyLeds(gw()), { status: 'on', internet: 'on', wan: 'on', wifi2: 'act', wifi5: 'act', lan: 'on' });
  const busy = M.cudyLeds(gw({ wanTraffic: { downstream_bps: 2_000_000 } }));
  assert.equal(busy.wan, 'act');
  assert.equal(busy.internet, 'act');
  const noWan = M.cudyLeds(gw({ wanConnected: false, ssids: [{ ssid: 'a', band: '2.4 GHz' }] }));
  assert.equal(noWan.wan, 'off');
  assert.equal(noWan.wifi5, 'off');
  assert.equal(M.cudyLeds(gw({ wanConnected: undefined })).wan, 'off', 'unknown WAN is not lit');
  // Q4: a network the router reports as switched off sends nothing, in either order
  const mixed = [{ ssid: 'a', band: '2.4 GHz', off: true }, { ssid: 'a', band: '5 GHz' }, { ssid: 'b', band: '5 GHz', off: true }];
  for (const ssids of [mixed, [...mixed].reverse()]) {
    const leds = M.cudyLeds(gw({ ssids }));
    assert.deepEqual([leds.wifi2, leds.wifi5], ['off', 'act']);
  }
  const off = M.cudyLeds(gw({ status: 'offline' }));
  assert.ok(Object.values(off).every(v => v === 'off'), 'an offline router lights nothing');
});

test('switch LEDs and throughput', () => {
  const p = (o) => ({ ifIndex: 1, name: 'port 1', alias: null, operUp: true, adminUp: true, speedMbps: 1000, rxBps: 0, txBps: 0, routers: [], ...o });
  assert.equal(M.switchActLed(p(), true), 'on');
  assert.equal(M.switchActLed(p({ rxBps: 60_000 }), true), 'act');
  assert.equal(M.switchActLed(p(), false), 'off');
  assert.equal(M.switchActLed(p({ adminUp: false }), true), 'off');
  assert.equal(M.switchGigLed(p({ speedMbps: 100 }), true), false);
  assert.equal(M.switchThroughputBps([p({ rxBps: 1000, txBps: 500 }), p({ rxBps: null, txBps: null })], true), 1500);
  assert.equal(M.switchThroughputBps([p({ rxBps: null, txBps: null })], true), null);
  assert.equal(M.switchThroughputBps([p({ rxBps: 1 })], false), null);
  assert.equal(M.rateText(12_300_000), '12,3 Mbit/s');
});

test('history series skip points without the value (history before load5)', () => {
  assert.deepEqual(M.historySeries([{ ts: 1, cpu: 1 }, { ts: 2, cpu: 2, load5: 3 }], 'load5'), [3]);
  assert.deepEqual(M.historySeries(undefined, 'cpu'), []);
});

test('gateway card: the router card of the owner\'s picture (no device face), CPU + RAM lines', () => {
  const out = renderToStaticMarkup(React.createElement(M.GatewayNode, {
    gateway: gw(), selected: false, dimmed: false, onSelect() {}, onHover() {},
  }));
  // 2026-12-06: every router uses the same drawn card; the Cudy front face is gone
  assert.match(out, /router-card router-card--gateway/);
  assert.doesNotMatch(out, /dev-face/);
  assert.equal((out.match(/<polyline/g) ?? []).length, 2, 'CPU and RAM sparklines');
  assert.match(out, /class="rc-spark__fill"/, 'RAM as an area');
  assert.equal((out.match(/data-port-anchor=/g) ?? []).length, 3, 'one jack per reported port');
}

);

test('Cudy gradients use tokens through style (a var() in an SVG attribute would not resolve)', () => {
  const src = readFileSync(join(here, 'CudyWr3000Face.tsx'), 'utf8');
  assert.doesNotMatch(src, /stopColor="var\(/);
  assert.match(CSS, /\.cd-led-on \{ fill: var\(--dev-led-blue\)/);
});
