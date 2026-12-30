// Router card (gateway + access points), cables to the jacks, moving cards.
// Plan: docs/plans/2026-12-06-topology-router-card.md
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/routercard-test/bundle.mjs');
const CSS = readFileSync(join(here, '../topology.css'), 'utf8');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './routerCardModel';",
        "export * from './nodeOffsets';",
        "export { RouterCard, headLabel } from './RouterCard';",
        "export { trafficJackFilter } from './trafficJacks';",
        "export { routerTrafficRows } from '../enterprise/traffic/trafficTopology';",
        "export { nodeZoomTarget } from '../layout';",
        "export { computeEdgesFromBounds, portAnchorKey, wanPortKey } from '../layout';",
        "export { GatewayNode } from '../components/GatewayNode';",
        "export { APNode } from '../components/APNode';",
        "export { MOCK_DATA as mockData, MOCK_GATEWAY_PORT_STATS, mockPoll } from '../mockData';",
        "export { adaptPortStat } from '../api';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const port = (name, o = {}) => ({ name, up: true, speed_mbps: 1000, ...o });
const gw = (over = {}) => ({
  id: 'gw', name: 'Gateway', model: 'Cudy WR3000 v1', ip: '192.0.2.1', wanIp: '198.51.100.7',
  uptime: '8d 9h', status: 'online', cpuLoad: 7, memUsage: 48,
  cpuHistoryBackend: [{ ts: 1, cpu: 5, mem: 47 }, { ts: 2, cpu: 7, mem: 48 }],
  vlans: [{ id: 10, interface: 'br-lan.10', status: 'up' }, { id: 30, interface: 'br-lan.30', status: 'down' }],
  portStats: [port('lan2'), port('wan', { role: 'wan' }), port('lan1', { up: false, speed_mbps: null }), port('lan10')],
  ...over,
});
const ap = (over = {}) => ({
  id: 'ap1', name: 'AP 1', model: 'Cudy WR3000 v1', ip: '192.0.2.11', uplinkType: 'wired', uplinkTo: 'gw',
  clientCount: 4, backhaulSignal: -60, status: 'online', cpuLoad: 3, memUsage: 30,
  gatewayPort: 'lan2', apPort: 'wan', vlanTags: [20, 10],
  portStats: [port('wan', { role: 'wan', vlanIds: [10, 20] }), port('lan1', { up: false, speed_mbps: null })],
  ...over,
});
const render = (el) => renderToStaticMarkup(el);

// ── Model: only real values, "—" otherwise ──────────────────────────────────

test('ports: WAN first, then by number; speed and VLAN text; no link = no speed', () => {
  const ports = M.cardPorts(gw().portStats);
  assert.deepEqual(ports.map(p => p.label), ['WAN', 'LAN1', 'LAN2', 'LAN10']);
  assert.equal(ports[0].vlan, 'Internet', 'a WAN port without VLAN ids');
  assert.equal(ports[1].speed, M.DASH, 'no link, no speed');
  assert.equal(ports[2].vlan, M.DASH, 'a LAN port without VLAN ids');
  assert.equal(M.portSpeedText(2500), '2,5 Gbit/s');
  assert.equal(M.portSpeedText(100), '100 Mbit/s');
  assert.equal(M.portSpeedText(null), M.DASH);
  assert.equal(M.portVlanText(port('lan1', { vlanIds: [30, 10, 10] })), '10 · 30');
  assert.deepEqual(M.cardPorts([{ name: '', up: true }, null].filter(Boolean)), [], 'nameless ports are not drawn');
});

test('gateway model: values from the snapshot, missing ones are the dash', () => {
  const m = M.gatewayCardModel(gw(), 12);
  assert.equal(m.lan, '192.0.2.1');
  assert.equal(m.wan, '198.51.100.7');
  assert.equal(m.uptime, '8d 9h');
  assert.deepEqual(m.memHistory, [47, 48]);
  assert.deepEqual(m.vlans, [{ id: 10, state: 'up' }, { id: 30, state: 'down' }]);
  const bare = M.gatewayCardModel(gw({ wanIp: '', uptime: '', cpuLoad: undefined, memUsage: undefined, cpuHistoryBackend: [] }), null);
  assert.equal(bare.wan, M.DASH);
  assert.equal(bare.uptime, M.DASH);
  assert.equal(M.percentText(bare.cpu), M.DASH);
  assert.equal(bare.clients, null);
});

test('AP model: no WAN address and no uptime in the snapshot → dash; VLANs from ports, uplink and clients', () => {
  const m = M.apCardModel(ap({ primaryVlanId: 40 }));
  assert.equal(m.wan, M.DASH);
  assert.equal(m.uptime, M.DASH);
  assert.deepEqual(m.vlans.map(v => v.id), [10, 20, 40]);
  assert.equal(m.clients, 4);
});

// ── LEDs ────────────────────────────────────────────────────────────────────

test('LEDs: link lit with link, activity blinks only with measured traffic, offline is dark', () => {
  const [wan, lan1] = M.cardPorts(ap().portStats);
  assert.deepEqual(M.portLeds(wan, undefined, true), { link: 'on', act: 'off' }, 'no counters: steady');
  assert.deepEqual(M.portLeds(wan, 10, true), { link: 'on', act: 'off' }, 'a trickle stays steady');
  assert.deepEqual(M.portLeds(wan, 50_000, true), { link: 'on', act: 'act' });
  assert.deepEqual(M.portLeds(lan1, 50_000, true), { link: 'off', act: 'off' }, 'no link: dark');
  assert.deepEqual(M.portLeds(wan, 50_000, false), { link: 'off', act: 'off' }, 'router offline: dark');
  assert.ok(M.blinkSeconds(10_000_000) < M.blinkSeconds(1_000), 'more traffic blinks faster');
});

test('activity: rate from two polls; reboot (counter back) and missing counters give none', () => {
  const a = M.counterSample([port('wan', { rxBytes: 1000, txBytes: 0 }), port('lan1')], 0);
  const b = M.counterSample([port('wan', { rxBytes: 31000, txBytes: 0 }), port('lan1')], 30_000);
  assert.deepEqual(a.bytes, { wan: 1000 }, 'lan1 reports no counter');
  assert.deepEqual(M.portRates(a, b), { wan: 1000 });
  assert.deepEqual(M.portRates(null, b), {}, 'first poll: nothing measured yet');
  const back = M.counterSample([port('wan', { rxBytes: 10 })], 60_000);
  assert.deepEqual(M.portRates(b, back), {}, 'counter went back (reboot)');
  assert.deepEqual(M.portRates(b, { at: 30_000, bytes: { wan: 99999 } }), {}, 'no time passed');
});

// ── Rendered card ───────────────────────────────────────────────────────────

test('gateway card: the parts of the picture, a jack per port with the anchor, POWER and RESET', () => {
  const out = render(React.createElement(M.GatewayNode, {
    gateway: gw(), selected: false, dimmed: false, onSelect() {}, onHover() {}, clientCount: 12, onTopology() {},
  }));
  for (const part of ['rc-head', 'rc-pill--online', 'rc-kv', 'rc-perf', 'rc-vlans', 'rc-tiles', 'rc-rear', 'rc-foot', 'rc-topo-btn']) {
    assert.match(out, new RegExp(`class="[^"]*${part}`), part);
  }
  assert.match(out, />Online</);
  assert.match(out, /POWER/);
  assert.match(out, /RESET/);
  assert.match(out, /<b>12<\/b> Clients/);
  // 1.59.2 (P3-7): German words on the card
  assert.match(out, />Topologie</);
  assert.doesNotMatch(out, /Link:|Speed:|>Topology<|>Up<|>Down</);
  assert.match(out, /<span>Kabel: <em>aktiv<\/em><\/span><span title="Geschwindigkeit">Tempo: <em>1 Gbit\/s<\/em><\/span>/);
  assert.match(out, /Kabel: <em>getrennt<\/em>/);
  assert.match(out, /title="LAN1: keine Verbindung"/);
  // P3-9: the head is reachable by keyboard and says what Enter does
  assert.match(out, /<header class="rc-head" tabindex="0" role="group" aria-keyshortcuts="Enter" aria-label="Gateway: Enter öffnet die Details">/);
  const anchors = [...out.matchAll(/data-port-anchor="([^"]+)"/g)].map(m => m[1]);
  assert.deepEqual(anchors, ['wan', 'lan1', 'lan2', 'lan10']);
  assert.match(out, /class="rc-jack rc-jack--down" data-port-anchor="lan1"/, 'no link: dark jack');
  assert.equal((out.match(/class="rc-plug"/g) ?? []).length, 3, 'a plug in every jack with link');
  assert.match(out, /--rc-cols:4/);
  assert.match(out, /class="rc-tile rc-tile--up rc-tile--wan"/);
  assert.match(out, /data-vlan="30"[^>]*>VLAN 30</);
});

test('AP card: the same card; WAN and uptime as dash, clients open the list', () => {
  const out = render(React.createElement(M.APNode, {
    ap: ap(), clients: [], selected: false, dimmed: false, onSelect() {}, onHover() {}, onToggleExpand() {}, expanded: true,
  }));
  assert.match(out, /router-card router-card--ap/);
  assert.match(out, /<span class="rc-label">WAN<\/span><span class="rc-value">—<\/span>/);
  assert.match(out, /<span class="rc-label">Uptime<\/span><span class="rc-value">—<\/span>/);
  assert.match(out, /class="rc-clients rc-clients--button expanded"[^>]*aria-expanded="true"/);
  assert.doesNotMatch(out, /rc-topo-btn/, 'no Topology button without a handler');
});

test('five or more ports: five tiles a row at most, the card grows with the ports', () => {
  const many = Array.from({ length: 8 }, (_, i) => port(`lan${i + 1}`));
  const out = render(React.createElement(M.GatewayNode, {
    gateway: gw({ portStats: [port('wan', { role: 'wan' }), ...many] }), selected: false, dimmed: false, onSelect() {}, onHover() {},
  }));
  assert.match(out, /--rc-cols:5;--rc-ports:9/);
  assert.equal((out.match(/data-port-anchor=/g) ?? []).length, 9);
  const none = render(React.createElement(M.GatewayNode, {
    gateway: gw({ portStats: [] }), selected: false, dimmed: false, onSelect() {}, onHover() {},
  }));
  assert.doesNotMatch(none, /rc-tiles|rc-jacks/, 'no ports reported: no tiles, no jacks');
  assert.match(none, /POWER/);
});

test('highlighted cable: its jack lights up', () => {
  const out = render(React.createElement(M.GatewayNode, {
    gateway: gw(), selected: false, dimmed: false, onSelect() {}, onHover() {}, highlightedPorts: new Set(['lan2']),
  }));
  assert.match(out, /class="rc-jack rc-jack--up rc-jack--hi" data-port-anchor="lan2"/);
});

// ── Cables end at the jacks ─────────────────────────────────────────────────

const data = (over = {}) => ({
  gateway: gw(), accessPoints: [ap()], clients: [], switchNodes: [], timestamp: 1, ...over,
});
const B = (cx, cy, w = 400, h = 300) => ({ cx, cy, w, h });

test('cable: from the gateway jack to the AP jack, leaving each card on the side facing the other', () => {
  const bounds = new Map([['internet', B(500, 40, 80, 80)], ['gw', B(500, 400)], ['ap1', B(300, 900)]]);
  const ports = new Map([[M.portAnchorKey('gw', 'lan2'), 560], [M.portAnchorKey('ap1', 'wan'), 260], [M.portAnchorKey('gw', 'wan'), 420]]);
  const edges = M.computeEdgesFromBounds(data(), bounds, ports);
  const e = edges.find(x => x.id === 'edge-gw-ap1');
  assert.equal(e.path, 'M 560 550 C 560 650, 260 650, 260 750');
  assert.equal(e.sourceAnchor, 'lan2');
  assert.equal(e.targetAnchor, 'wan');
  const inet = edges.find(x => x.id === 'edge-internet-gw');
  assert.equal(inet.path, 'M 500 80 L 420 250', 'Internet ends at the WAN jack');
  assert.equal(M.wanPortKey(data()), 'wan');
  // the AP dragged above the gateway: the cable leaves the gateway at the top
  const up = M.computeEdgesFromBounds(data(), new Map([['gw', B(500, 900)], ['ap1', B(300, 300)]]), ports)
    .find(x => x.id === 'edge-gw-ap1');
  assert.equal(up.path, 'M 560 750 C 560 600, 260 600, 260 450');
});

test('cable: unknown or undrawn port → card centre as before, no anchor', () => {
  const bounds = new Map([['gw', B(500, 400)], ['ap1', B(300, 900)]]);
  const e = M.computeEdgesFromBounds(data(), bounds).find(x => x.id === 'edge-gw-ap1');
  assert.equal(e.path, 'M 500 550 C 500 650, 300 650, 300 750');
  assert.equal(e.sourceAnchor, undefined);
  assert.equal(e.targetAnchor, undefined);
});

test('cable: switch ports dock by ifIndex', () => {
  const sw = { id: 'sw1', label: 'Switch', apCount: 1, managed: true, uplink: { gatewayPort: 'lan1', switchPort: 24, provenance: 'measured', conflict: null } };
  const d = data({ switchNodes: [sw], accessPoints: [ap({ uplinkTo: 'sw1', switchPort: 7 })] });
  const bounds = new Map([['gw', B(500, 400)], ['sw1', B(500, 800, 700, 200)], ['ap1', B(300, 1200)]]);
  const ports = new Map([['gw|lan1', 470], ['sw1|if:24', 780], ['sw1|if:7', 340], ['ap1|wan', 250]]);
  const edges = M.computeEdgesFromBounds(d, bounds, ports);
  assert.equal(edges.find(x => x.id === 'edge-gw-sw1').path, 'M 470 550 C 470 625, 780 625, 780 700');
  assert.equal(edges.find(x => x.id === 'edge-sw1-ap1').path, 'M 340 900 C 340 975, 250 975, 250 1050');
});

// ── Moving cards ────────────────────────────────────────────────────────────

test('offsets: stored text is checked, zero removes, drag divides by zoom, arrows step', () => {
  assert.deepEqual(M.parseOffsets('{"gw":{"x":10.4,"y":-3},"bad":{"x":"1"},"zero":{"x":0,"y":0}}'), { gw: { x: 10, y: -3 } });
  assert.deepEqual(M.parseOffsets('not json'), {});
  assert.deepEqual(M.parseOffsets('[1,2]'), {});
  assert.deepEqual(M.withOffset({ gw: { x: 5, y: 5 } }, 'gw', 0, 0), {});
  assert.deepEqual(M.withOffset({}, 'ap1', 1e9, -20), { ap1: { x: 20000, y: -20 } }, 'kept within bounds');
  assert.deepEqual(M.dragTo({ x: 10, y: 0 }, 50, -20, 0.5), { x: 110, y: -40 });
  assert.equal(M.passedThreshold(2, 2), false);
  assert.equal(M.passedThreshold(3, 3), true);
  assert.deepEqual(M.keyStep('ArrowLeft', false), { x: -10, y: 0 });
  assert.deepEqual(M.keyStep('ArrowDown', true), { x: 0, y: 40 });
  assert.equal(M.keyStep('a', false), null);
  assert.equal(M.offsetsKey({ b: { x: 1, y: 2 }, a: { x: 3, y: 4 } }), 'a:3,4;b:1,2');
});

test('offsets: remembered in the browser; a storage that throws remembers nothing and breaks nothing', () => {
  const mem = new Map();
  const s = { getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v), removeItem: k => mem.delete(k) };
  M.saveOffsets({ gw: { x: 40, y: 0 } }, s);
  assert.deepEqual(M.loadOffsets(s), { gw: { x: 40, y: 0 } });
  M.saveOffsets({}, s);
  assert.equal(mem.has(M.OFFSETS_KEY), false, 'reset clears the entry');
  // with a shared arrangement only what differs from it is this browser's own
  const shared = { gw: { x: 5, y: 5 } };
  M.saveOffsets({}, s, shared);
  assert.equal(M.hasOwnLayout(s), true, 'back at the plain place is a choice of its own');
  assert.deepEqual(M.loadOffsets(s), {});
  M.saveOffsets(shared, s, shared);
  assert.equal(M.hasOwnLayout(s), false);
  const broken = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() { throw new Error('blocked'); } };
  assert.deepEqual(M.loadOffsets(broken), {});
  assert.equal(M.hasOwnLayout(broken), false);
  assert.doesNotThrow(() => M.saveOffsets({ gw: { x: 1, y: 1 } }, broken));
  M.saveMotionOff(true, s);
  assert.equal(M.loadMotionOff(s), true);
  assert.equal(M.loadMotionOff(broken), false);
});

// ── CSS: motion, phone ──────────────────────────────────────────────────────

test('CSS: LED blink and cable trail stop with reduced motion or the motion switch; phone keeps the card on screen', () => {
  assert.match(CSS, /\.owl-no-motion \*, \.owl-no-motion \*::before, \.owl-no-motion \*::after \{ animation: none !important; transition: none !important; \}/);
  assert.match(CSS, /@media \(prefers-reduced-motion: reduce\) \{\s*\.edge-trail \{ display: none; \}/);
  assert.match(CSS, /\.rc-head \{[^}]*touch-action: none;/, 'moving a card does not scroll the page');
  const phone = CSS.slice(CSS.lastIndexOf('@media (max-width: 480px)'));
  assert.match(phone, /\.node-card\.router-card \{ width: min\(var\(--rc-w\), calc\(100vw - 16px\)\); \}/);
  assert.match(phone, /\.rc-tiles \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  // PR #121: the phone tab bar and the hidden minimap stay
  assert.match(CSS, /\.topo-app \.minimap \{ display: none; \}/);
});

// ── Review fixes ────────────────────────────────────────────────────────────

test('cable: a wired AP without a named port is not guessed onto its WAN jack', () => {
  const bounds = new Map([['gw', B(500, 400)], ['ap1', B(300, 900)]]);
  const ports = new Map([[M.portAnchorKey('ap1', 'wan'), 260]]);
  const d = data({ accessPoints: [ap({ apPort: undefined, uplinkType: 'wired' })] });
  const e = M.computeEdgesFromBounds(d, bounds, ports).find(x => x.id === 'edge-gw-ap1');
  assert.equal(e.targetAnchor, undefined);
  assert.match(e.path, /, 300 750$/, 'ends at the AP card centre');
});

test('activity: rates are dropped after 2.5 change intervals without a change (150 s … 660 s)', () => {
  assert.equal(M.ratesStaleMs(80_000), 200_000);
  assert.equal(M.ratesStaleMs(30_000), 150_000, 'a 30 s fetch interval does not race the 60 s poll');
  assert.equal(M.ratesStaleMs(300_000), 660_000);
  assert.equal(M.ratesStaleMs(NaN), 150_000);
});

test('cable tap: the hit path does not start a pan (it is in the pan exclusion list)', () => {
  const layer = readFileSync(join(here, '../components/ConnectionLayer.tsx'), 'utf8');
  const view = readFileSync(join(here, '../TopologyView.tsx'), 'utf8');
  assert.match(layer, /className="edge-hit"/);
  assert.match(view, /closest\('[^']*\.edge-hit[^']*'\)\) return;/);
});

test('CSS: many jacks wrap inside the rear panel instead of running out of the card', () => {
  const rule = /\.rc-jacks \{([^}]*)\}/.exec(CSS)[1];
  assert.match(rule, /flex-wrap: wrap/);
  assert.match(rule, /min-width: 0/);
});

test('CSS: the card layer lets the pointer through to the cables, cards still take it', () => {
  assert.match(CSS, /\.topo-layout \{ pointer-events: none; \}/);
  assert.match(CSS, /\.topo-layout \* \{ pointer-events: auto; \}/);
  assert.match(CSS, /\.topo-layout :is\([^)]*\.topo-col-ap[^)]*\) \{\s*pointer-events: none;/);
});

// ── Only real sockets (2026-12-06: the real gateway showed twelve "ports") ──

const anchorsOf = html => [...html.matchAll(/data-port-anchor="([^"]+)"/g)].map(m => m[1]);
const tilesOf = html => [...html.matchAll(/class="rc-tile rc-tile--[^"]*"[^>]*>.*?<b>([^<]+)<\/b>/g)].map(m => m[1]);

test('real gateway: Wi-Fi, WireGuard and the DSA conduit are no ports, WAN then LAN1..3', () => {
  const gwMock = M.mockData.gateway;
  const names = gwMock.portStats.map(p => p.name);
  for (const n of ['eth0', 'phy0-ap0', 'phy1-ap0', 'wg0']) assert.ok(names.includes(n), `mock carries ${n}`);
  assert.deepEqual(M.cardPorts(gwMock.portStats).map(p => p.key), ['wan', 'lan1', 'lan2', 'lan3']);
  const html = renderToStaticMarkup(React.createElement(M.GatewayNode, {
    gateway: gwMock, selected: false, dimmed: false, onSelect() {}, onHover() {},
  }));
  assert.deepEqual(anchorsOf(html), ['wan', 'lan1', 'lan2', 'lan3']);
  assert.deepEqual(tilesOf(html), ['WAN', 'LAN1', 'LAN2', 'LAN3']);
  assert.doesNotMatch(html, /PHY|WG0|ETH0/);
});

test('access point with one socket: exactly one tile and one jack', () => {
  const one = M.mockData.accessPoints.find(a => a.id === 'ap5');
  assert.deepEqual(M.cardPorts(one.portStats).map(p => p.key), ['eth0']);
  const html = renderToStaticMarkup(React.createElement(M.APNode, {
    ap: one, selected: false, dimmed: false, onSelect() {}, onHover() {}, clients: [],
  }));
  assert.deepEqual(anchorsOf(html), ['eth0']);
});

test('jack flag survives the adapter; missing flag stays unknown', () => {
  assert.equal(M.adaptPortStat({ name: 'wg0', up: true, jack: false }).jack, false);
  assert.equal(M.adaptPortStat({ name: 'lan1', up: true, jack: true }).jack, true);
  assert.equal(M.adaptPortStat({ name: 'lan1', up: true }).jack, undefined);
});

test('older snapshot without the flag: names decide, eth0 beside switch ports is the CPU port', () => {
  const p = (name) => ({ name, up: true, speed_mbps: 1000 });
  const gwOld = ['eth0', 'lan1', 'lan2', 'phy0-ap0', 'phy1-ap1', 'wg0', 'wlan0', 'tun0', 'br-lan', 'lan1.10', 'wan'].map(p);
  assert.deepEqual(M.cardPorts(gwOld).map(x => x.key), ['wan', 'lan1', 'lan2']);
  // a repeater whose only socket is eth0
  assert.deepEqual(M.cardPorts([p('eth0'), p('phy0-ap0')]).map(x => x.key), ['eth0']);
  // DSA LAN with its WAN on eth1 (no "wan" port): eth1 is the WAN socket
  assert.ok(M.cardPorts(['eth1', 'lan1', 'lan2'].map(p)).map(x => x.key).includes('eth1'));
  // two plain ethernet sockets, no switch
  assert.deepEqual(M.cardPorts([p('eth0'), p('eth1')]).map(x => x.key), ['eth0', 'eth1']);
  // once one port carries the flag, an unflagged one is not trusted
  assert.deepEqual(M.cardPorts([{ ...p('wan'), jack: true }, p('lan9')]).map(x => x.key), ['wan']);
});

test('tile VLAN line: two VLANs and a count, the tooltip names all', () => {
  const [port] = M.cardPorts([{ name: 'lan3', up: true, speed_mbps: 1000, vlanIds: [40, 10, 30, 20], jack: true }]);
  assert.equal(port.vlan, '10 · 20 +2');
  assert.equal(port.vlanTitle, 'VLAN 10, 20, 30, 40');
  const [two] = M.cardPorts([{ name: 'lan2', up: true, speed_mbps: 1000, vlanIds: [20, 10], jack: true }]);
  assert.equal(two.vlan, '10 · 20');
});

// ── Activity from real snapshots (byte counters through the adapter) ────────

test('adapter keeps the byte counters; missing or broken ones are null', () => {
  const a = M.adaptPortStat({ name: 'wan', up: true, rx_bytes: 1000, tx_bytes: 500 });
  assert.equal(a.rxBytes, 1000);
  assert.equal(a.txBytes, 500);
  const b = M.adaptPortStat({ name: 'wan', up: true, rx_bytes: 'x' });
  assert.equal(b.rxBytes, null);
  assert.equal(b.txBytes, null);
});

test('activity: the backend rate is there on the first look; unknown stays unknown', () => {
  const ports = M.cardPorts([
    M.adaptPortStat({ name: 'lan1', up: true, speed_mbps: 1000, jack: true, rx_rate: 1000, tx_rate: 500 }),
    M.adaptPortStat({ name: 'lan2', up: true, speed_mbps: 1000, jack: true, rx_rate: 0, tx_rate: null }),
    M.adaptPortStat({ name: 'lan3', up: true, speed_mbps: 1000, jack: true, rx_rate: null, tx_rate: 'x' }),
  ]);
  assert.deepEqual(M.backendRates(ports), { lan1: 1500, lan2: 0 });
});

test('two real snapshots: the LED blinks where the counters moved, quiet where they froze', () => {
  const snap = (rx) => [
    { name: 'wan', up: true, speed_mbps: 1000, jack: true, rx_bytes: rx, tx_bytes: 0 },
    { name: 'lan3', up: true, speed_mbps: 1000, jack: true, rx_bytes: 5, tx_bytes: 5 },
  ].map(M.adaptPortStat);
  const s1 = M.counterSample(snap(1_000_000), 0);
  const s2 = M.counterSample(snap(4_000_000), 60_000);
  const rates = M.portRates(s1, s2);
  const [wan, lan3] = M.cardPorts(snap(4_000_000));
  assert.equal(M.portLeds(wan, rates.wan, true).act, 'act');
  assert.equal(M.portLeds(lan3, rates.lan3, true).act, 'off');
  // a snapshot without counters gives no rate at all
  assert.deepEqual(M.counterSample([{ name: 'wan', up: true, speed_mbps: 1000 }].map(M.adaptPortStat), 0).bytes, {});
});

test('mock gateway ports are written in the backend format and pass the adapter', () => {
  const raw = M.MOCK_GATEWAY_PORT_STATS;
  for (const p of raw) {
    assert.equal(typeof p.rx_bytes, 'number', `${p.name} has counters`);
    assert.ok(!('rxBytes' in p) && !('vlanIds' in p) && !('connectedDevices' in p), `${p.name} is snake_case`);
  }
  assert.deepEqual(M.mockData.gateway.portStats, raw.map(M.adaptPortStat));
  // the dev poll moves wan, leaves lan3
  const next = M.mockPoll(1).gateway.portStats;
  const byName = n => next.find(p => p.name === n);
  assert.ok(byName('wan').rxBytes > raw.find(p => p.name === 'wan').rx_bytes);
  assert.equal(byName('lan3').rxBytes, raw.find(p => p.name === 'lan3').rx_bytes);
});

// ── 1.59.2: browser check fixes (P3-8, P3-9, P3-14) ─────────────────────────

test('P3-8: the Topologie zoom keeps the card inside the view (phone ≈ 1×, desktop 2×)', () => {
  // 359 px card on a 375 px phone: 2× made it 718 px
  const phone = M.nodeZoomTarget(359, 375);
  assert.ok(phone * 359 <= 375 - 16 + 0.001, `card ${phone * 359} px wider than the view`);
  assert.ok(phone > 0.9 && phone <= 1);
  assert.equal(M.nodeZoomTarget(340, 1280), 2, 'room enough: 2× as before');
  assert.equal(M.nodeZoomTarget(340, 430), (430 - 16) / 340);
  assert.equal(M.nodeZoomTarget(5000, 375), 0.25, 'never below the minimum zoom');
  assert.equal(M.nodeZoomTarget(0, 375), 1, 'no width measured: 1×');
});

test('P3-9: AP head is focusable, names the arrow keys when movable', () => {
  assert.equal(M.headLabel('AP 1', true), 'AP 1: Enter öffnet die Details, Pfeiltasten verschieben die Karte');
  const out = render(React.createElement(M.APNode, {
    ap: ap(), clients: [], selected: true, dimmed: false, onSelect() {}, onHover() {}, onDragStart() {}, onDragKey() {},
  }));
  assert.match(out, /<header class="rc-head" tabindex="0" role="group" aria-keyshortcuts="Enter" aria-label="AP 1: Enter öffnet die Details, Pfeiltasten verschieben die Karte">/);
});

test('P3-14: traffic rows list the sockets only, not lo or phy*-ap*', () => {
  const rate = { rxBps: 1000, txBps: 2000, downBps: null, upBps: null, coverage: null, utilizationPct: null, utilizationReason: 'link_speed_unknown', linkMbps: null };
  const t = { state: 'available', reason: null, wan: null, wanPoints: 0, ports: { lan1: rate, lo: rate, 'phy0-ap0': rate, 'phy1-ap0': rate, wan: rate } };
  const labels = rows => rows.map(r => r.label);
  // without a filter (old callers): every measured port
  assert.deepEqual(labels(M.routerTrafficRows(t)), ['WAN', 'LAN1', 'LO', 'PHY0-AP0', 'PHY1-AP0', 'WAN']);
  // snapshot without jack flags: by name
  assert.deepEqual(labels(M.routerTrafficRows(t, M.trafficJackFilter([port('lan1'), port('wan')]))), ['WAN', 'LAN1', 'WAN']);
  // with jack flags: the backend decides, unknown names are no socket
  const flagged = [port('lan1', { jack: true }), port('wan', { jack: false })];
  assert.deepEqual(labels(M.routerTrafficRows(t, M.trafficJackFilter(flagged))), ['WAN', 'LAN1']);
  // no port list at all: still no lo / Wi-Fi rows
  assert.deepEqual(labels(M.routerTrafficRows(t, M.trafficJackFilter(undefined))), ['WAN', 'LAN1', 'WAN']);
});
