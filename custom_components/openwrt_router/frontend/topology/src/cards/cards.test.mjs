// The two dashboard cards: configuration, search, the shared problem count, the store.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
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
        "export { dashboardForm, miniForm } from './configForm';",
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
  for (const [form, parse] of [[M.dashboardForm(), M.parseDashboardConfig], [M.miniForm(), M.parseMiniConfig]]) {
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

test('problems: exactly as many rows as the panel counts', () => {
  const rows = M.problemRows(M.MOCK_DATA);
  assert.ok(rows.length > 0);
  assert.equal(rows.length, M.collectProblems(M.MOCK_DATA).total);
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
