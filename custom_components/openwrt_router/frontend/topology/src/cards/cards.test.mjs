// The dashboard cards: configuration, search, the shared problem count, the store.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/cards-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './cardModel';",
        "export { CardStore, errorText } from './cardStore';",
        "export { TopologyFetchError } from '../api';",
        "export { MOCK_DATA } from '../mockData';",
        "export { internetInfo } from '../simple/simpleModel';",
        "export { collectProblems } from '../useAlerts';",
        "export { dashboardForm, mapForm, miniForm, panelForm } from './configForm';",
        "export * from './mapModel';",
        "export * from './panelView';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent', external: ['react'],
  });
  M = await import(pathToFileURL(outFile).href);
});

const dev = (over) => ({
  id: 'x', kind: 'device', name: '', hostname: '', ip: '', mac: '', manufacturer: '', routerId: 'r', where: 'Flur',
  link: 'wlan', band: '', status: 'online', stale: false, ...over,
});

test('config: defaults, order kept, duplicates dropped, unknown keys named', () => {
  assert.deepEqual(M.parseDashboardConfig({ type: 't' }).sections, M.DEFAULT_SECTIONS);
  assert.deepEqual(M.parseDashboardConfig({ sections: ['devices', 'search', 'devices'] }).sections, ['devices', 'search']);
  assert.deepEqual(M.parseMiniConfig({ items: [] }).items, []);
  assert.throws(() => M.parseDashboardConfig({ sections: ['toString'] }), /toString/);
  assert.throws(() => M.parseMiniConfig({ items: 'internet' }), /Liste/);
  assert.equal(M.parseDashboardConfig({ rows: 'x' }).rows, 5);
  assert.equal(M.parseDashboardConfig({ rows: 99 }).rows, 20);
  assert.equal(M.parseDashboardConfig({}).view, 'simple');
});

test('config: the tap target stays inside Home Assistant', () => {
  assert.equal(M.parseMiniConfig({ navigation_path: '/lovelace/netz' }).navigation_path, '/lovelace/netz');
  for (const bad of ['//evil.example', '/\\evil.example', 'https://evil.example', 'javascript:alert(1)', 5]) {
    assert.equal(M.parseMiniConfig({ navigation_path: bad }).navigation_path, '/openwrt-topology');
  }
});

test('editor: every option of the form is a real option with a label', () => {
  for (const [form, parse] of [[M.dashboardForm(), M.parseDashboardConfig], [M.miniForm(), M.parseMiniConfig], [M.mapForm(), M.parseMapConfig], [M.panelForm(), M.parsePanelConfig]]) {
    const parsed = parse({});
    for (const field of form.schema) {
      assert.ok(field.name in parsed, field.name);
      assert.notEqual(form.computeLabel(field), field.name);
      if (field.default !== undefined) assert.deepEqual(parsed[field.name], field.default, field.name);
    }
  }
});

test('search: a MAC address in every common spelling, also in part', () => {
  const rows = [dev({ id: 'a', name: 'Drucker', mac: '02:00:5E:AB:CD:EF' }), dev({ id: 'b', name: 'Lampe', mac: '02:00:5e:11:22:33' })];
  for (const q of ['02:00:5e:ab:cd:ef', '02-00-5E-AB-CD-EF', '0200.5eab.cdef', '02005eabcdef', 'AB:CD', 'abcd', 'cd:e']) {
    assert.deepEqual(M.searchDevices(rows, q).map(r => r.id), ['a'], q);
  }
  assert.equal(M.macQuery('fe'), null);
  assert.equal(M.macQuery('10.0.0.12'), null);
  assert.equal(M.macQuery('drucker'), null);
});

test('search: name without accents and case, IP, manufacturer, router; every word counts', () => {
  const rows = [
    dev({ id: 'a', name: 'Küche Display', ip: '192.0.2.10', manufacturer: 'Google', where: 'aP-Büro' }),
    dev({ id: 'b', name: 'Handy', ip: '192.0.2.11', manufacturer: 'Apple' }),
  ];
  const ids = q => M.searchDevices(rows, q).map(r => r.id);
  assert.deepEqual(ids('kuche'), ['a']);
  assert.deepEqual(ids('KÜCHE google'), ['a']);
  assert.deepEqual(ids('küche apple'), []);
  assert.deepEqual(ids('192.0.2.11'), ['b']);
  assert.deepEqual(ids('büro'), ['a']);
  assert.deepEqual(ids('   '), []);
});

test('search: names that start with the word first, absent devices last', () => {
  const rows = [
    dev({ id: 'away', kind: 'away', name: 'Handy alt' }), dev({ id: 'mid', name: 'Mein Handy' }), dev({ id: 'top', name: 'Handy' }),
  ];
  assert.deepEqual(M.searchDevices(rows, 'handy').map(r => r.id), ['top', 'mid', 'away']);
});

test('absent devices: only trackers of this integration, never one that is here', () => {
  const tracker = (mac, state = 'not_home') => ({ state, last_changed: '2026-01-01T00:00:00Z', attributes: { mac, friendly_name: 'Handy' } });
  const hass = {
    entities: {
      'device_tracker.a': { platform: 'openwrt_router' }, 'device_tracker.b': { platform: 'openwrt_router' },
      'device_tracker.c': { platform: 'other' }, 'device_tracker.d': { platform: 'openwrt_router' }, 'sensor.e': { platform: 'openwrt_router' },
    },
    states: {
      'device_tracker.a': tracker('02:00:00:00:00:01'), 'device_tracker.b': tracker('02:00:00:00:00:02'),
      'device_tracker.c': tracker('02:00:00:00:00:03'), 'device_tracker.d': tracker('02:00:00:00:00:04', 'unavailable'),
    },
  };
  const rows = M.awayDevices(hass, [dev({ mac: '02:00:00:00:00:02' })]);
  assert.deepEqual(rows.map(r => r.mac), ['02:00:00:00:00:01']);
  assert.deepEqual(M.awayDevices(null, []), []);
});

test('absent devices: last sighting, not the last restart; names without the router, or the ones the user gave', () => {
  const at = '2026-01-02T03:04:05+00:00';
  const tracker = (mac, name, more = {}) => ({
    state: 'not_home', last_changed: '2026-02-01T00:00:00Z', attributes: { mac, friendly_name: name, ...more },
  });
  const entity = { platform: 'openwrt_router', device_id: 'd1' };
  const hass = {
    entities: { 'device_tracker.a': entity, 'device_tracker.b': entity, 'device_tracker.c': entity },
    devices: { d1: { name: 'Flur' } },
    states: {
      'device_tracker.a': tracker('02:00:00:00:00:01', 'Flur Handy', { last_seen: at }),
      'device_tracker.b': tracker('00:00:5E:00:53:02', 'Flur 00:00:5E:00:53:02', { vendor: 'Muster' }),
      'device_tracker.c': tracker('02:00:00:00:00:03', 'Flur tablet'),
    },
  };
  const known = new Map([['02:00:00:00:00:03', {
    mac: '02:00:00:00:00:03', ha_name: 'Tablet Küche', hostname: 'tablet', ip: '192.0.2.3', manufacturer: null, vendor: null,
    random_mac: true, link: null, router: null, record: { name: 'Tablet Küche', kind: 'tablet' },
  }]]);
  const rows = M.awayDevices(hass, [], known);
  assert.deepEqual(rows.map(r => r.name), ['Handy', 'Muster …53:02', 'Tablet Küche']);
  assert.deepEqual(rows.map(r => r.lastSeen), [Date.parse(at), undefined, undefined]);
  assert.equal(rows[2].ip, '192.0.2.3');
});

test('order: present first, unknown last, by name, time, router and reception', () => {
  const rows = [
    dev({ id: 'gone-old', kind: 'away', name: 'A', where: '', lastSeen: 1000 }),
    dev({ id: 'gone-unknown', kind: 'away', name: 'B', where: '' }),
    dev({ id: 'gone-new', kind: 'away', name: 'C', where: '', lastSeen: 9000 }),
    dev({ id: 'x10', name: 'Lampe 10', where: 'Büro', since: 50, signal: -80 }),
    dev({ id: 'x2', name: 'Lampe 2', where: 'Flur', since: 900, signal: -50 }),
    dev({ id: 'cable', name: 'NAS', where: 'Büro', link: 'kabel' }),
  ];
  const ids = sort => M.sortDevices(rows, sort).map(r => r.id);
  assert.deepEqual(ids('name'), ['x2', 'x10', 'cable', 'gone-old', 'gone-unknown', 'gone-new']);
  assert.deepEqual(ids('recent'), ['x10', 'x2', 'cable', 'gone-new', 'gone-old', 'gone-unknown']);
  assert.deepEqual(ids('router').slice(0, 3), ['x10', 'cable', 'x2']);
  assert.deepEqual(ids('signal').slice(0, 3), ['x10', 'x2', 'cable']);
  assert.equal(rows[0].id, 'gone-old'); // the input stays as it is
});

test('order: the choice is remembered, an unusable one is ignored', () => {
  const mem = new Map();
  const store = { getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  assert.deepEqual(M.loadListChoice(store), { show: 'online', sort: null });
  M.saveListChoice({ show: 'offline', sort: 'name' }, store);
  assert.deepEqual(M.loadListChoice(store), { show: 'offline', sort: 'name' });
  for (const bad of ['{', '5', 'null', '{"show":"x","sort":"toString"}']) {
    mem.set(M.LIST_KEY, bad);
    assert.deepEqual(M.loadListChoice(store), { show: 'online', sort: null }, bad);
  }
  assert.equal(M.effectiveSort('online', null), 'name');
  assert.equal(M.effectiveSort('offline', null), 'recent');
  assert.equal(M.effectiveSort('offline', 'signal'), 'recent');
});

test('problems: exactly as many rows as the panel counts', () => {
  // a busy router as the warning: weak reception is a hint and no row (1.73.0)
  const data = { ...M.MOCK_DATA, gateway: { ...M.MOCK_DATA.gateway, cpuLoad: 95 } };
  const rows = M.problemRows(data);
  assert.ok(rows.length > 1);
  assert.equal(rows.length, M.collectProblems(data).total);
  assert.ok(M.collectProblems(data).hintClients.length > 0);
  assert.equal(new Set(rows.map(r => r.id)).size, rows.length);
  const firstWarn = rows.findIndex(r => r.level === 'warn');
  assert.ok(rows.slice(firstWarn).every(r => r.level === 'warn'));
  for (const r of rows) assert.doesNotMatch(r.text, /dBm|CPU|RAM|Backhaul/, r.id);
});

test('internet: the rule of the panel, with a short word for the tile', () => {
  const at = (gateway, extra = {}) => {
    const data = { gateway: { status: 'online', ...gateway }, ...extra };
    const net = M.internetState(data);
    const { tone, label, detail } = M.internetInfo(data);
    assert.deepEqual([net.level, net.label, net.detail], [tone, label, detail]);
    return [net.level, net.short];
  };
  assert.deepEqual(at({ wanConnected: true, pingMs: 9 }), ['ok', 'läuft']);
  assert.deepEqual(at({ wanConnected: true, pingMs: null }), ['warn', 'gestört']);
  assert.deepEqual(at({ wanConnected: true, pingMs: 250 }), ['warn', 'langsam']);
  assert.deepEqual(at({ wanConnected: false, pingMs: 9 }), ['ok', 'läuft']); // an answer beats the flag
  assert.deepEqual(at({ wanConnected: false, pingMs: null }), ['bad', 'weg']);
  assert.deepEqual(at({ wanConnected: false }), ['unknown', 'unbekannt']); // no ping reading yet
  assert.deepEqual(at({ status: 'offline', wanConnected: true }), ['unknown', 'unbekannt']);
  assert.deepEqual(at({}), ['unknown', 'unbekannt']);
  assert.deepEqual(at({}, { noRouters: true }), ['unknown', 'unbekannt']);
});

test('devices: no reception without a reading or with old data', () => {
  const wlan = { hostname: '', ip: '', mac: '', apId: 'gw', signal: -80, band: '5 GHz', status: 'online', connectionType: 'wireless' };
  const rows = M.deviceRows({ ...M.MOCK_DATA, clients: [
    { ...wlan, id: 'a', name: 'ohne Messwert', signalKnown: false }, { ...wlan, id: 'b', name: 'alt', stale: true },
    { ...wlan, id: 'c', name: 'aktuell', signalKnown: true }, { ...wlan, id: 'd', name: 'offen', connectionType: 'unknown', band: '' },
  ] });
  assert.deepEqual(rows.map(r => r.signal), [undefined, undefined, -80, undefined]);
  assert.deepEqual(M.weakDevices(rows).map(r => r.id), ['c']);
  assert.equal(rows[3].link, 'unknown');
});

test('devices: the placeholder signal of a cable device is never shown', () => {
  const data = { ...M.MOCK_DATA, clients: [
    { id: 'c', name: 'NAS', hostname: '', ip: '', mac: '', apId: 'gw', signal: -65, band: '5 GHz', status: 'online', connectionType: 'wired' },
    { id: 'w', name: 'Handy', hostname: '', ip: '', mac: '', apId: 'gw', signal: -76, band: '5 GHz', status: 'warning', connectionType: 'wireless' },
  ] };
  const [cable, wifi] = M.deviceRows(data);
  assert.deepEqual([cable.link, cable.signal, cable.band], ['kabel', undefined, '']);
  assert.deepEqual([wifi.link, wifi.signal, M.isWeak(wifi)], ['wlan', -76, true]);
});

test('routers: filter by HA device; an unknown device shows none instead of all', () => {
  const data = { ...M.MOCK_DATA, gateway: { ...M.MOCK_DATA.gateway, entryId: 'e1' } };
  const hass = { devices: { d1: { config_entries: ['e1'] } } };
  assert.equal(M.routerRows(data, M.configuredEntries(hass, [])).length, 1 + data.accessPoints.length);
  assert.deepEqual(M.routerRows(data, M.configuredEntries(hass, ['d1'])).map(r => r.id), ['gw']);
  assert.deepEqual(M.routerRows(data, M.configuredEntries(hass, ['gone'])), []);
});

test('store: one request for several cards, old data kept on a failure, dropped without access', async () => {
  globalThis.document = { hidden: false, addEventListener() {}, removeEventListener() {} };
  let now = 1_000_000;
  let calls = 0;
  let next = async () => M.MOCK_DATA;
  const store = new M.CardStore(() => { calls += 1; return next(); }, () => now);
  store.setHass({});
  assert.equal(calls, 0); // nobody is looking
  const off = [store.subscribe(() => {}), store.subscribe(() => {})];
  await new Promise(r => setImmediate(r));
  assert.equal(calls, 1);
  assert.equal(store.state.data, M.MOCK_DATA);

  now += 30_000;
  next = async () => { throw new TypeError('network'); };
  await store.refresh();
  assert.equal(store.state.data, M.MOCK_DATA);
  assert.equal(store.state.at, 1_000_000);
  next = async () => { throw new M.TopologyFetchError('HTTP 403', 403); };
  await store.refresh();
  assert.equal(store.state.data, null);
  assert.match(M.errorText(store.state.error.status), /Administrator/);

  globalThis.document.hidden = true;
  await store.refresh();
  assert.equal(calls, 3);
  off.forEach(f => f());
});

test('store: the device list is asked for once in five minutes, a failure changes nothing', async () => {
  globalThis.document = { hidden: false, addEventListener() {}, removeEventListener() {} };
  let now = 1_000_000;
  let calls = 0;
  let told = 0;
  let answer = async () => ({ devices: [{ mac: '02:00:00:00:00:0A' }] });
  const store = new M.CardStore(async () => M.MOCK_DATA, () => now, () => { calls += 1; return answer(); });
  await store.loadKnown();
  assert.equal(calls, 0); // not connected yet
  store.setHass({});
  const off = store.subscribe(() => { told += 1; });
  await new Promise(r => setImmediate(r));
  told = 0;
  await Promise.all([store.loadKnown(), store.loadKnown()]);
  assert.deepEqual([calls, told, [...store.known.keys()]], [1, 1, ['02:00:00:00:00:0a']]);
  now += 5 * 60_000;
  answer = async () => { throw new TypeError('network'); };
  await store.loadKnown();
  assert.deepEqual([calls, told, store.known.size], [2, 1, 1]);
  off();
});

// ── Map card ─────────────────────────────────────────────────────────────

const ap = (id, uplinkTo, over = {}) => ({
  id, name: id, model: '', ip: '', uplinkType: 'wired', uplinkTo, clientCount: 0, backhaulSignal: -60, status: 'online',
  entryId: `e-${id}`, gatewayPort: 'lan1', ...over,
});
const net = (accessPoints, over = {}) => ({
  timestamp: '', clients: [], switchNodes: [], accessPoints,
  gateway: { id: 'gw', name: 'Haupt', model: '', ip: '', wanIp: '', uptime: '', status: 'online', wanConnected: true, pingMs: 9, entryId: 'e-gw' },
  ...over,
});
const shape = n => (n.children.length ? { [n.id]: n.children.map(shape) } : n.id);
const all = n => [n, ...n.children.flatMap(all)];
const SWITCH = { id: 'sw', label: 'Switch', apCount: 1, managed: true, reachable: true, uplink: { gatewayPort: 'lan2', switchPort: 1, provenance: 'observed', conflict: null } };

test('internet: the rates of the last hour, without a false 0 for a gap', () => {
  const data = points => ({ ...M.MOCK_DATA, gateway: { ...M.MOCK_DATA.gateway, cpuHistoryBackend: points } });
  assert.deepEqual(M.rateHistory(data([{ ts: 1, cpu: 1 }, { ts: 2, cpu: 1, down: 5, up: 0 }, { ts: 3, cpu: 1, down: null }]), 'down'), [5]);
  assert.deepEqual(M.rateHistory(data([{ ts: 2, cpu: 1, down: 5, up: 0 }]), 'up'), [0]);
  assert.deepEqual(M.rateHistory(data(undefined), 'down'), []);
});

test('map config: the options of the older hand-installed card stay valid', () => {
  const c = M.parseMapConfig({
    type: 'custom:openwrt-topology-card', gateway_entity: 'sensor.heim_network_topology', title: 'Netz',
    nodes: [{ id: 'heim_flur', label: 'Flur oben', connection_type: 'Kabel' }, { id: 'ohne_namen' }, null],
    show_animations: false, show_stats: false, compact: true, glow_intensity: 'high',
  });
  assert.deepEqual(c.labels, [['heim_flur', 'Flur oben']]);
  assert.deepEqual([c.title, c.design, c.show_animations, c.show_stats, c.compact, c.glow_intensity], ['Netz', 'owl', false, false, true, 'high']);
  assert.equal(M.parseMapConfig({ glow_intensity: 'toString' }).glow_intensity, 'normal');
  assert.throws(() => M.parseMapConfig({ nodes: 'flur' }), /nodes/);
});

test('map labels: found over the entity of the router, else over its name; the rest keeps its name', () => {
  const hass = {
    entities: {
      'sensor.heim_flur_uptime': { platform: 'openwrt_router', device_id: 'd1' },
      'sensor.fremd_uptime': { platform: 'other', device_id: 'd2' },
    },
    devices: { d1: { config_entries: ['e-a'] }, d2: { config_entries: ['e-c'] } },
  };
  const data = net([ap('a', 'gw'), ap('b', 'gw', { name: 'AP-Büro 2' }), ap('c', 'gw')]);
  const out = M.withLabels(data, [['heim_flur', 'Flur oben'], ['ap_b_ro_2', 'Büro'], ['fremd', 'falsch'], ['weg', 'nie']], hass);
  assert.deepEqual(out.accessPoints.map(r => r.name), ['Flur oben', 'Büro', 'c']);
  assert.equal(data.accessPoints[0].name, 'a'); // the shared snapshot is untouched
  assert.equal(M.withLabels(data, [], hass), data);
});

test('map tree: every router and switch of the snapshot appears once, under its real uplink', () => {
  const data = net([ap('far', 'near', { uplinkType: 'repeater', backhaulSignal: -80, backhaulSignalKnown: true }), ap('near', 'gw'), ap('desk', 'sw')], { switchNodes: [SWITCH] });
  const tree = M.buildTree(data, null, false);
  assert.deepEqual(shape(tree), { internet: [{ gw: [{ sw: ['desk'] }, { near: ['far'] }] }] });
  assert.deepEqual(M.pathTo(tree, 'far'), ['far', 'near', 'gw', 'internet']);
  const mock = all(M.buildTree(M.MOCK_DATA, null, true)).map(n => n.id);
  assert.equal(new Set(mock).size, mock.length);
  assert.equal(mock.length, 2 + M.MOCK_DATA.accessPoints.length + M.MOCK_DATA.switchNodes.length);
});

test('map tree: a loop, an unknown parent and a filter lose no router', () => {
  const ids = (data, shown = null) => all(M.buildTree(data, shown, false)).map(n => n.id).sort();
  assert.deepEqual(ids(net([ap('a', 'b'), ap('b', 'a'), ap('c', 'c'), ap('d', 'gone')])), ['a', 'b', 'c', 'd', 'gw', 'internet']);
  const data = net([ap('far', 'near'), ap('near', 'gw'), ap('desk', 'sw')], { switchNodes: [SWITCH] });
  assert.deepEqual(shape(M.buildTree(data, new Set(['e-far']), false)), { internet: [{ gw: ['far'] }] });
  assert.deepEqual(shape(M.buildTree(data, new Set(['e-desk']), false)), { internet: [{ gw: [{ sw: ['desk'] }] }] });
});

test('map lines: only what was measured is stated', () => {
  const link = (over, extra = {}, expert = false) => {
    const { kind, sure, level, text } = M.buildTree(net([ap('a', 'gw', over)], extra), null, expert).children[0].children[0].link;
    return [kind, sure, level, text];
  };
  assert.deepEqual(link({ gatewayPortSpeed: 2500 }), ['kabel', true, 'ok', 'Kabel · 2,5 Gbit/s']);
  assert.deepEqual(link({ gatewayPortSpeed: 1000 }, {}, true), ['kabel', true, 'ok', 'Kabel · LAN1 · 1 Gbit/s']);
  assert.deepEqual(link({ uplinkProvenance: 'inferred' }), ['kabel', false, 'ok', 'Kabel (vermutet)']);
  assert.deepEqual(link({ uplinkType: 'mesh' }), ['wlan', false, 'ok', 'WLAN (vermutet)']); // -60 is only a placeholder
  const repeater = { uplinkType: 'repeater', backhaulSignal: -80, backhaulSignalKnown: true };
  assert.deepEqual(link(repeater), ['wlan', true, 'warn', 'WLAN · Empfang schwach']);
  assert.deepEqual(link(repeater, {}, true), ['wlan', true, 'warn', 'WLAN · -80 dBm']);
  assert.deepEqual(link({ ...repeater, status: 'offline' }), ['wlan', true, 'bad', 'WLAN · alte Daten']);
  const vague = { unknownDirectionLinks: [{ id: 'x', a: 'a', b: 'z' }] };
  assert.deepEqual(link({ gatewayPort: undefined }, vague), ['unknown', false, 'unknown', 'Verbindungsweg unbekannt']);
  assert.deepEqual(link({}, vague), ['kabel', true, 'ok', 'Kabel']);
  // no link known at all: the place at the main router is only where it is drawn
  assert.deepEqual(link({ gatewayPort: undefined, uplinkGuess: 'none' }), ['unknown', false, 'unknown', 'Verbindungsweg unbekannt']);
  const place = over => M.routerAsDevice(M.routerRows(net([ap('a', 'gw', over)])).find(r => r.id === 'a')).where;
  assert.match(place({}), /^Kabel an /);
  assert.equal(place({ uplinkGuess: 'none' }), 'Verbindungsweg unbekannt');
  assert.equal(M.routerAsDevice(M.routerRows(net([])).find(r => r.main)).where, 'Hauptrouter');
  const sw = over => M.buildTree(net([], { switchNodes: [{ ...SWITCH, ...over }] }), null, false).children[0].children[0].link.text;
  assert.deepEqual([sw({}), sw({ uplink: { ...SWITCH.uplink, provenance: 'inferred' } }), sw({ uplink: undefined })],
    ['Kabel', 'Kabel (vermutet)', 'Anschluss unbekannt']);
});

test('map layout: boxes stay inside the card and never overlap, wide or narrow', () => {
  const tree = M.buildTree(M.MOCK_DATA, null, true);
  const chain = M.buildTree(net(['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'].map((id, i, l) => ap(id, i ? l[i - 1] : 'gw'))), null, false);
  const modes = new Set();
  for (const [root, width] of [[tree, 280], [tree, 466], [tree, 1100], [tree, 2400], [chain, 150], [chain, 280], [chain, 900]]) {
    const l = M.layoutMap(root, width, n => (n.kind === 'internet' ? 54 : 72));
    modes.add(l.mode);
    assert.equal(l.boxes.length, all(root).length);
    assert.equal(l.lines.length, l.boxes.length - 1);
    for (const line of l.lines) assert.doesNotMatch(line.d, /NaN|undefined/);
    l.boxes.forEach((a, i) => {
      assert.ok(a.x >= -0.01 && a.x + a.w <= width + 0.01 && a.w > 60 && a.y + a.h <= l.height, `${a.node.id} at ${width}`);
      for (const b of l.boxes.slice(i + 1)) {
        assert.ok(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y, `${a.node.id}/${b.node.id} at ${width}`);
      }
    });
  }
  assert.deepEqual([...modes].sort(), ['list', 'tree']);
});

test('panel card: view, tab and height; a tab alone means the expert view', () => {
  assert.deepEqual(M.parsePanelConfig({}), { view: 'simple', tab: 'topology', height: null });
  assert.deepEqual(M.panelStart(M.parsePanelConfig({ tab: 'enterprise/security' })), { view: 'expert', tab: 'enterprise', module: 'security' });
  assert.deepEqual(M.panelStart(M.parsePanelConfig({ view: 'expert', tab: 'clients' })), { view: 'expert', tab: 'clients', module: null });
  assert.equal(M.parsePanelConfig({ height: 99999 }).height, 8000);
  assert.equal(M.parsePanelConfig({ height: '100vh;x' }).height, null);
  for (const tab of ['toString', 'enterprise/x', 5]) assert.throws(() => M.parsePanelConfig({ tab }), /Möglich/);
});

test('panel card: only the bundle Home Assistant registered for this user', () => {
  const hass = url => ({ panels: { 'openwrt-topology': { config: { _panel_custom: { module_url: url } } } } });
  const url = '/openwrt_router_topology/dist/topology-bundle.js?v=1';
  assert.equal(M.panelModuleUrl(hass(url)), url);
  for (const bad of [null, {}, { panels: {} }, hass('https://evil.example/x.js'), hass(5)]) assert.equal(M.panelModuleUrl(bad), null);
});

test('panel card: every Enterprise module of the panel can be chosen', () => {
  const src = join(here, '..');
  const files = readdirSync(src, { recursive: true }).filter(f => String(f).endsWith('register.ts')).map(f => readFileSync(join(src, String(f)), 'utf8'));
  const count = files.reduce((n, t) => n + (t.match(/^registerEnterpriseTab\(\{/gm) ?? []).length, 0);
  assert.ok(count > 5);
  assert.equal(Object.keys(M.PANEL_TABS).filter(t => t.startsWith('enterprise/')).length, count);
});

// ── Q4: Wi-Fi rows say only what the routers report now ──────────────────

const wifiNet = (gwSsids, aps) => ({
  timestamp: '2026-12-31T10:00:00Z', clients: [], switchNodes: [],
  gateway: { id: 'gw', name: 'gw', model: '', ip: '', wanIp: '', uptime: '', status: 'online', ssids: gwSsids },
  accessPoints: aps.map(([id, ssids, status = 'online']) => ({
    id, name: id, model: '', ip: '', uplinkType: 'wired', uplinkTo: 'gw', clientCount: 0, backhaulSignal: -50, status, ssids,
  })),
});
const on = (ssid, channel = 36) => ({ ssid, band: '5 GHz', channel });
const off = (ssid, channel = 100) => ({ ssid, band: '5 GHz', channel, off: true });
const wifiRow = (data, ssid) => M.wifiRows(data).find(w => w.ssid === ssid);

test('wifi rows: a network that is switched off is no sending router, in either order', () => {
  for (const order of [[on('Haus'), off('Haus')], [off('Haus'), on('Haus')]]) {
    const data = wifiNet([order[0]], [['ap1', [order[1]]], ['ap2', [on('Haus', 44)]], ['ap3', [off('Haus', 149)]]]);
    const row = wifiRow(data, 'Haus');
    assert.equal(row.routers, 2, 'two of four routers send it');
    assert.deepEqual(row.channels, ['36', '44'], 'the channel of a network that is off is no channel in use');
    assert.equal(row.off, false);
  }
});

test('wifi rows: off on every router is "off", not "4 routers"', () => {
  const data = wifiNet([off('Gast'), on('Haus')], [['ap1', [off('Gast')]], ['ap2', [off('Gast')]], ['ap3', [off('Gast')]]]);
  const row = wifiRow(data, 'Gast');
  assert.deepEqual([row.routers, row.silent, row.off], [0, 0, true]);
  assert.deepEqual([row.bands, row.channels], [[], []]);
  assert.equal(M.wifiRowText(row), 'ausgeschaltet');
  assert.deepEqual(M.wifiRows(data).map(w => w.ssid), ['Haus', 'Gast'], 'sending networks first');
});

test('wifi rows: a router that does not answer is not counted as sending', () => {
  const data = wifiNet([on('Haus')], [['ap1', [on('Haus', 44)]], ['ap2', [on('Haus', 149)], 'offline'], ['ap3', [on('Haus', 52), on('Werkstatt', 52)], 'offline']]);
  const row = wifiRow(data, 'Haus');
  assert.deepEqual([row.routers, row.silent, row.off], [2, 2, false]);
  assert.deepEqual(row.channels, ['36', '44'], 'old channels are no current ones');
  assert.equal(M.wifiRowText(row), '2 Router · 2 antworten nicht · 5 GHz');
  const lost = wifiRow(data, 'Werkstatt');
  assert.deepEqual([lost.routers, lost.silent, lost.off, lost.channels], [0, 1, false, []]);
  assert.equal(M.wifiRowText(lost), 'Router antwortet nicht · 5 GHz');
  // back again: everything counts as before
  data.accessPoints.forEach(a => { a.status = 'online'; });
  assert.equal(M.wifiRowText(wifiRow(data, 'Haus')), '4 Router · 5 GHz');
  assert.equal(M.wifiRowText(wifiRow(data, 'Werkstatt')), '1 Router · 5 GHz');
});
