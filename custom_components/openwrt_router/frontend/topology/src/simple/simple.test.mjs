// View "Einfach" and the switch to "Experte" (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/simple-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './viewMode';",
        "export * from './simpleModel';",
        "export * from './foldModel';",
        "export { SimpleView } from './SimpleView';",
        "export * from './tasks';",
        "export * from './expertTargets';",
        "export { registerEnterpriseTab, openEnterpriseTab, entrySection } from '../enterprise/registry';",
        "export { EnterpriseView } from '../components/EnterpriseView';",
        "export { TaskList } from './TaskList';",
        "export { PanelRoot } from './PanelRoot';",
        "export * from './GuestWifiCard';",
        "export * from './guestApi';",
        "export { TopologyFetchError } from '../api';",
        "export { collectProblems, collectAlerts } from '../useAlerts';",
        "export { SettingsView } from '../components/SettingsView';",
        "export { TopologyView } from '../TopologyView';",
        "export { MOCK_DATA } from '../mockData';",
        "export { fitTransform } from '../layout';",
        "export { CompareView } from '../components/CompareView';",
        "export { adaptSnapshot } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const client = (id, signal, extra = {}) => ({
  id, name: `Gerät ${id}`, hostname: `host-${id}`, ip: '192.0.2.50', mac: 'de:ad:be:ef:00:01', apId: 'gw',
  category: 'other', signal, band: '5 GHz', status: signal < -70 ? 'warning' : 'online', ...extra,
});
const ap = (id, extra = {}) => ({
  id, name: `AP ${id}`, model: 'Test', ip: '192.0.2.2', uplinkType: 'wired', uplinkTo: 'gw', clientCount: 0,
  backhaulSignal: -50, status: 'online', ...extra,
});
const net = ({ gateway = {}, accessPoints = [], clients = [], ...rest } = {}) => ({
  timestamp: '2026-12-27T10:00:00Z',
  gateway: { id: 'gw', name: 'Router Test', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime: '', status: 'online', wanConnected: true, pingMs: 12, ...gateway },
  accessPoints, clients, switchNodes: [], ...rest,
});
const store = (init = {}) => {
  const m = new Map(Object.entries(init));
  return { getItem: k => m.get(k) ?? null, setItem: (k, v) => { m.set(k, v); } };
};
const plain = data => M.plainProblems(M.collectProblems(data));
const head = data => M.headline(data, plain(data));
const simple = data => renderToStaticMarkup(React.createElement(M.SimpleView, { data, onViewChange: noop, onOpenExpert: noop }));
const root = isAdmin => renderToStaticMarkup(React.createElement(M.PanelRoot, { data: net(), isAdmin }));

test('admins start with "Experte", everybody else with "Einfach"; a saved choice wins', () => {
  assert.equal(M.initialViewMode(true, null), 'expert');
  assert.equal(M.initialViewMode(false, null), 'simple');
  assert.equal(M.initialViewMode(true, 'simple'), 'simple');
  assert.equal(M.initialViewMode(false, 'expert'), 'expert');
  assert.match(root(false), /simple-app/);
  assert.doesNotMatch(root(false), /first-choice/);
});

test('an administrator without a choice is asked once which view it should be', () => {
  assert.equal(M.needsFirstChoice(true, false, null), true);
  assert.equal(M.needsFirstChoice(false, false, null), false, 'everybody else starts with "Einfach" unasked');
  assert.equal(M.needsFirstChoice(true, false, 'expert'), false);
  assert.equal(M.needsFirstChoice(true, false, 'simple'), false);
  assert.equal(M.needsFirstChoice(true, true, null), false, 'a dashboard card says where to start');
  const asked = root(true);
  assert.match(asked, /Wie möchtest du dein Netzwerk sehen\?/);
  assert.match(asked, /Einfach wählen/);
  assert.match(asked, /Experte wählen/);
  assert.doesNotMatch(asked, /topo-sidebar/);
  const card = renderToStaticMarkup(React.createElement(M.PanelRoot, { data: net(), isAdmin: true, start: { view: 'expert', tab: 'topology' } }));
  assert.match(card, /topo-sidebar/);
});

test('a line reads tone and sentence from its card and moves up only when the card warns', () => {
  assert.equal(M.readTone('simple-problem simple-tone--warn'), 'warn');
  assert.equal(M.readTone('backups-head simple-tone--bad'), 'bad');
  assert.equal(M.readTone('simple-tone--ok'), 'ok');
  assert.equal(M.readTone('simple-tone--nonsense x'), null);
  assert.equal(M.readTone('simple-card'), null);
  assert.equal(M.foldAttention('warn'), true);
  assert.equal(M.foldAttention('bad'), true);
  assert.equal(M.foldAttention('ok'), false);
  assert.equal(M.foldAttention('unknown'), false);
  assert.equal(M.foldAttention(null), false);
  // open: the line does not move away while somebody presses in it
  assert.equal(M.foldOrder(null, true), undefined);
  assert.equal(M.foldOrder(false, false), undefined);
  assert.deepEqual(M.foldOrder(false, true), { order: 4 });
  assert.deepEqual(M.foldOrder(true, false), { order: 1 });
  assert.equal(M.shortText('  Alles  im\nüblichen Rahmen '), 'Alles im üblichen Rahmen');
  const long = M.shortText('Wort '.repeat(40));
  assert.ok(long.length <= M.FOLD_STATUS_MAX + 1 && long.endsWith('…') && !long.includes('  '));
});

test('"Einfach" shows state, problems and devices; every other topic is one closed line', () => {
  const html = simple(net({ accessPoints: [ap('a'), ap('b', { status: 'offline' })], clients: [client('1', -50)] }));
  assert.match(html, /Mehr über dein Netzwerk/);
  const line = /<section class="simple-fold[^"]*"[^>]*>.*?<span class="simple-fold__title">Router<\/span><span class="simple-fold__status">2 von 3 laufen<\/span>/s.exec(html);
  assert.ok(line, 'the routers are a line with their state');
  assert.doesNotMatch(line[0].slice(0, 80), /simple-fold--attention/, 'the router that is down is already named under "Was ist los?"');
  assert.match(html, /aria-expanded="false"/);
  assert.match(html, /class="simple-fold__body" hidden=""/);
  assert.ok(html.indexOf('simple-devices') < html.indexOf('Mehr über dein Netzwerk'));
  assert.doesNotMatch(simple(net({ noRouters: true })), /Mehr über dein Netzwerk/);
});

test('the choice is remembered; junk or a blocked storage never throws', () => {
  const s = store();
  M.saveViewMode('simple', s);
  assert.equal(M.loadViewMode(s), 'simple');
  assert.equal(M.loadViewMode(store({ [M.VIEW_KEY]: 'admin' })), null);
  const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
  assert.equal(M.loadViewMode(blocked), null);
  assert.doesNotThrow(() => M.saveViewMode('expert', blocked));
});

test('the switch is reachable from both views and from the settings', () => {
  assert.match(simple(net()), /aria-pressed="true"[^>]*>Einfach<.*aria-pressed="false"[^>]*>Experte</);
  const expert = props => renderToStaticMarkup(React.createElement(M.TopologyView, { data: net(), ...props }));
  assert.match(expert({ onViewChange: noop }), /status-bar__simple/);
  assert.match(expert({ onViewChange: noop, initialTab: 'clients' }), /status-bar__simple/);
  assert.doesNotMatch(expert({}), /status-bar__simple/);
  assert.match(renderToStaticMarkup(React.createElement(M.SettingsView, { onViewChange: noop })), /ändert keine Rechte/);
});

test('Internet: says only what the data says', () => {
  const label = gateway => M.internetInfo(net({ gateway })).label;
  assert.equal(label({}), 'Internet läuft');
  assert.equal(label({ pingMs: undefined }), 'Wird geprüft'); // a line is no answer (status.test.mjs)
  assert.equal(label({ pingMs: 250 }), 'Reagiert langsam');
  assert.equal(label({ pingMs: null }), 'Antwortet nicht');
  assert.equal(label({ wanConnected: false, pingMs: null }), 'Kein Internet');
  assert.equal(label({ wanConnected: false, pingMs: 12 }), 'Internet läuft');
  // before the first ping "Kein Internet" would stand next to "Probleme: Keine"
  assert.equal(label({ wanConnected: false, pingMs: undefined }), 'Unbekannt');
  assert.equal(label({ wanConnected: undefined, pingMs: undefined }), 'Unbekannt');
  assert.equal(label({ status: 'offline', pingMs: undefined }), 'Ungeprüft');
  assert.equal(M.internetInfo(net({ noRouters: true })).label, 'Unbekannt');
});

test('Wi-Fi: on, partly on, switched off or unknown, only from what the routers report', () => {
  const on = [{ ssid: 'Zuhause', band: '5 GHz' }];
  const off = [{ ssid: 'Zuhause', band: '5 GHz', off: true }];
  const label = (gw, aps = []) => M.wifiInfo(net({ gateway: gw, accessPoints: aps })).label;
  assert.equal(label({ ssids: on }), 'WLAN läuft');
  assert.equal(label({ ssids: on }, [ap('1')]), 'WLAN läuft', 'a router without a reading is no fault');
  assert.equal(label({}, [ap('1', { ssids: on })]), 'WLAN läuft', 'a main router without Wi-Fi is no fault');
  assert.equal(label({ ssids: on }, [ap('1', { ssids: off })]), 'WLAN läuft', 'switched off on purpose is no fault');
  assert.equal(label({ ssids: on }, [ap('1', { ssids: on, status: 'offline' })]), 'An 1 von 2 Routern');
  assert.equal(label({ ssids: off }), 'Ausgeschaltet');
  assert.equal(label({ ssids: off }, [ap('1', { ssids: off })]), 'Ausgeschaltet');
  assert.equal(label({ ssids: off }, [ap('1')]), 'Unbekannt', 'a router without a reading may be sending');
  assert.equal(label({ ssids: off }, [ap('1', { ssids: on, status: 'offline' })]), 'Unbekannt');
  assert.equal(label({}), 'Unbekannt');
  assert.equal(M.wifiInfo(net({ noRouters: true, gateway: { ssids: on } })).label, 'Unbekannt');
  assert.match(simple(net({ gateway: { ssids: on } })), /simple-tile__title">WLAN<\/span><span class="simple-tile__value">WLAN läuft</);
});

test('the adapter marks networks that are off; the link of a repeater is no network for devices', () => {
  const iface = (id, attributes) => ({ id, type: 'interface', label: id, attributes: { band: '5g', ...attributes } });
  const ifaces = [
    iface('a', { ssid: 'An', enabled: true, mode: 'ap' }), iface('b', { ssid: 'Aus', enabled: false, mode: 'ap' }),
    iface('c', { ssid: 'Alt' }), iface('d', { ssid: 'Uplink', mode: 'Client' }),
    iface('e', { ssid: 'Doppelt', enabled: false }), iface('f', { ssid: 'Doppelt', enabled: true }),
  ];
  const data = M.adaptSnapshot({
    generated_at: '2026-12-30T10:00:00Z', interfaces: [], meta: {}, clients: [],
    nodes: [{ id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: {} }, ...ifaces],
    edges: ifaces.map(i => ({ id: i.id, from: 'gw', to: i.id, relationship: 'has_interface' })),
  });
  assert.deepEqual(data.gateway.ssids.map(s => [s.ssid, !!s.off]), [['An', false], ['Aus', true], ['Alt', false], ['Uplink', true], ['Doppelt', false]]);
});

test('the adapter takes the channel of the network that is on, whichever comes first (Q4)', () => {
  const iface = (id, attributes) => ({ id, type: 'interface', label: id, attributes: { band: '5g', ssid: 'Haus', mode: 'ap', ...attributes } });
  const adapt = ifaces => M.adaptSnapshot({
    generated_at: '2026-12-31T10:00:00Z', interfaces: [], meta: {}, clients: [],
    nodes: [{ id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: {} }, ...ifaces],
    edges: ifaces.map(i => ({ id: i.id, from: 'gw', to: i.id, relationship: 'has_interface' })),
  }).gateway.ssids;
  const sending = iface('a', { enabled: true, channel: 36 });
  const silent = iface('b', { enabled: false, channel: 100 });
  for (const order of [[sending, silent], [silent, sending]]) {
    assert.deepEqual(adapt(order), [{ ssid: 'Haus', band: '5 GHz', channel: 36 }]);
  }
  assert.deepEqual(adapt([silent]), [{ ssid: 'Haus', band: '5 GHz', channel: 100, off: true }]);
  // no traffic is not "off": only the router's own word switches a network off
  const quiet = { id: 'q', type: 'interface', label: 'q', status: 'inactive', attributes: { band: '5g', ssid: 'Haus', mode: 'ap', channel: 44, warning: 'inactive', rx_bytes: 0, tx_bytes: 0 } };
  assert.deepEqual(adapt([quiet]), [{ ssid: 'Haus', band: '5 GHz', channel: 44 }]);
});

test('"Muss ich etwas tun?": one sentence, never an all-clear without a reading', () => {
  const todo = (data, lines = 0, settled = true) => {
    data.gateway.ssids ??= [{ ssid: 'Zuhause', band: '5 GHz' }];
    return M.todoLine(data, plain(data), lines, settled);
  };
  assert.equal(todo(net()), 'Du musst nichts tun.');
  assert.equal(todo(net({ clients: [client('a', -85)] })), 'Du musst nichts tun.', 'poor reception is a hint');
  assert.equal(todo(net({ gateway: { pingMs: 300 } })), 'Du musst nichts tun.', 'slow internet passes by itself');
  assert.equal(todo(net({ accessPoints: [ap('1', { status: 'offline' })] })), 'Bitte sieh dir unten eine Sache an.');
  assert.equal(todo(net({ accessPoints: [ap('1', { status: 'offline' })] }), 1), 'Bitte sieh dir unten 2 Dinge an.');
  assert.equal(todo(net(), 1), 'Bitte sieh dir unten eine Sache an.', 'a line that warns counts');
  assert.equal(todo(net({ noRouters: true })), null);
  const quiet = net({ gateway: { ssids: [{ ssid: 'Zuhause', band: '5 GHz' }] } });
  assert.equal(todo(quiet), 'Du musst nichts tun.');
  assert.doesNotMatch(simple(quiet), /Du musst nichts tun\./, 'the page waits for its cards');
  assert.equal(todo(net(), 0, false), null, 'no all-clear while the cards may still be loading');
  assert.equal(todo(net(), 1, false), 'Bitte sieh dir unten eine Sache an.', 'a warning does not wait');
  assert.equal(todo(net({ gateway: { ssids: [] } })), null, 'nothing known about the Wi-Fi');
  assert.equal(todo(net({ gateway: { wanConnected: undefined, pingMs: undefined } })), null);
});

test('"Was möchtest du tun?": every task opens a line of the page that exists', () => {
  const view = readFileSync(join(here, 'SimpleView.tsx'), 'utf8');
  const topics = [...view.matchAll(/topic="([a-z]+)"/g)].map(m => m[1]);
  assert.equal(new Set(topics).size, topics.length, 'a topic names one line');
  assert.equal((view.match(/<Fold[\s>]/g) ?? []).length, topics.length, 'every line has its topic');
  topics.push(...[...readFileSync(join(here, '../vpn/VpnCard.tsx'), 'utf8').matchAll(/<Wrap topic="([a-z]+)"/g)].map(m => m[1]));
  assert.deepEqual(Object.keys(M.EXPERT_TARGETS).sort(), [...topics].sort(), 'every line has a target in "Experte", or null');
  assert.equal(M.TASKS.length, 7, 'with "Mein Internet geht nicht" above them: eight');
  for (const task of M.TASKS) for (const topic of task.topics) assert.ok(topics.includes(topic), `${task.id}: ${topic}`);
});

test('jump to "Experte": the tab exists, and it says what the line is called in "Einfach"', () => {
  const src = join(here, '..');
  const files = readdirSync(src, { recursive: true }).map(String).filter(f => /\.tsx?$/.test(f)).map(f => readFileSync(join(src, f), 'utf8'));
  const cards = files.join('\n');
  for (const [topic, target] of Object.entries(M.EXPERT_TARGETS)) {
    if (!target) continue;
    if (target.module) assert.match(cards, new RegExp(`(registerEnterpriseTab\\(\\{\\s*id: |TAB_ID = )'${target.module}'`), topic);
    if (target.name) assert.ok(new RegExp(`<h2[^>]*>${target.name.replace(/[()?]/g, '\\$&')}</h2>`).test(cards), `${topic}: no card is called "${target.name}"`);
  }
  M.registerEnterpriseTab({ id: 'security', title: 'Security Center', order: 1, component: () => 'inhalt' });
  assert.match(renderToStaticMarkup(React.createElement(M.EnterpriseView)), /In „Einfach“ heißt das „Sicherheit“\.[^]*inhalt/);
  const entry = { tab: 'security', objectType: null, objectId: null, versionId: null, routerId: null };
  M.openEnterpriseTab({ ...entry, fresh: true });
  assert.equal(M.entrySection('security', 'history', 'overview'), 'overview', 'a jump to the topic starts at the beginning');
  M.openEnterpriseTab(entry);
  assert.equal(M.entrySection('security', 'history', 'overview'), 'history', 'the Time Machine goes to the event');
  assert.equal(M.simpleName('weekly'), null, 'same name in both views: nothing to say');
});

test('a task without a line on the page is not offered; others learn who can do the rest', () => {
  const ids = shown => M.tasksFor(new Set(shown)).map(t => t.id);
  assert.deepEqual(ids([]), []);
  assert.deepEqual(ids(['usage', 'trouble']), ['slow', 'drops']);
  assert.deepEqual(M.tasksFor(new Set(['usage', 'choice']))[0].topics, ['choice', 'usage'], 'only the lines that are there');
  const list = lines => renderToStaticMarkup(React.createElement(M.TaskList, { lines: new Map(lines), onOpen: noop }));
  assert.equal(list([]), '');
  assert.match(list([['guest', 'Gäste-WLAN']]), /Besuch ins WLAN lassen[^]*kann ein Administrator/);
  assert.doesNotMatch(list([['guest', 'Gäste-WLAN'], ['backups', 'Router-Sicherungen']]), /kann ein Administrator/);
});

test('reception: three steps; none for cable, old data or a missing reading', () => {
  assert.deepEqual([-50, -65, -66, -75, -76].map(s => M.receptionOf(client('a', s))), ['gut', 'gut', 'mittel', 'mittel', 'schwach']);
  assert.equal(M.receptionOf(client('a', -65, { connectionType: 'wired' })), null);
  assert.equal(M.receptionOf(client('a', -65, { signalKnown: false })), null);
  assert.equal(M.receptionOf(client('a', -50, { stale: true })), null);
  assert.equal(M.connectionOf(client('a', -65, { band: '', isWifiClient: false })), 'unknown');
});

test('a Wi-Fi client without a reading keeps no invented reception through the adapter', () => {
  const data = M.adaptSnapshot({
    generated_at: '2026-12-27T10:00:00Z', edges: [], interfaces: [], meta: {},
    nodes: [
      { id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: { ping_ms: null, ping_pending: true } },
      { id: 'c1', type: 'client', label: 'c1', attributes: { mac: 'de:ad:be:ef:00:01', signal: null, is_wifi_client: true, connection_type: 'wireless' } },
    ],
    clients: [],
  });
  assert.equal(data.clients.length, 1);
  assert.equal(data.clients[0].signalKnown, false);
  // 0 dBm is what drivers send without a reading (seen at a real repeater)
  const node = signal => ({ id: 'c1', type: 'client', label: 'c1', attributes: { mac: 'de:ad:be:ef:00:01', signal } });
  const [zero, weak] = [0, -60].map(signal => M.adaptSnapshot({
    generated_at: '2026-12-27T10:00:00Z', edges: [], interfaces: [], meta: {}, clients: [],
    nodes: [{ id: 'gw', label: 'gw', type: 'router', role: 'gateway', attributes: {} }, node(signal)],
  }).clients[0]);
  assert.deepEqual([zero.signalKnown, zero.isWifiClient, weak.signalKnown, weak.signal], [false, true, true, -60]);
  assert.equal(M.receptionOf(data.clients[0]), null);
  // first poll after a start: no ping yet is unknown, not a problem
  assert.equal(M.collectProblems(data).total, 0);
  assert.equal(head(data).tone, 'unknown');
});

test('search: name, IP and MAC in every usual spelling', () => {
  const list = [client('a', -50, { name: 'Küche', mac: 'de:ad:be:ef:00:01' }), client('b', -50, { name: 'Büro', mac: 'de:ad:be:ef:00:02', ip: '192.0.2.77' })];
  const ids = q => M.findDevices(list, q).map(c => c.id).join();
  assert.equal(ids(''), 'b,a');
  assert.equal(ids(' küche '), 'a');
  assert.equal(ids('0.2.77'), 'b');
  for (const q of ['DE:AD:BE:EF:00:02', 'de-ad-be-ef-00-02', 'deadbeef0002', 'dead.beef.0002']) assert.equal(ids(q), 'b', q);
  assert.equal(ids('gibt es nicht'), '');
});

test('plain problems add up to the number of the expert view', () => {
  const nets = [
    net(),
    M.MOCK_DATA,
    net({ gateway: { status: 'offline' }, accessPoints: [ap('1', { status: 'offline' }), ap('2', { status: 'warning' })] }),
    net({ gateway: { status: 'warning', cpuLoad: 95, memUsage: 95, pingMs: 300, wanTraffic: { downstream_bps: 950e6 } } }),
    net({ gateway: { pingMs: null }, accessPoints: [ap('1', { clientCount: 40, uplinkType: 'mesh', backhaulSignal: -85 })], clients: [client('a', -72), client('b', -85), client('c', -50, { status: 'offline' })] }),
  ];
  for (const data of nets) {
    const p = M.collectProblems(data);
    const sum = groups => groups.reduce((n, g) => n + g.count, 0);
    assert.equal(sum(plain(data).filter(g => g.key !== 'reception')), p.total);
    assert.equal(sum(plain(data).filter(g => g.key === 'reception')), p.hints.filter(a => M.kindOfAlert(a) === 'reception').length + p.hintClients.length);
    const alerts = M.collectAlerts(data).filter(a => a.severity !== 'info');
    for (const a of alerts) assert.notEqual(M.kindOfAlert(a), 'other', `${a.id} has no plain text`);
  }
});

test('a rule of the future is still shown, never dropped', () => {
  assert.equal(M.kindOfAlert({ id: 'gw-new-rule' }), 'other');
});

test('headline: worst first, poor reception alone is no alarm', () => {
  assert.equal(head(net()).title, 'Alles in Ordnung');
  assert.equal(head(net({ gateway: { wanConnected: false, pingMs: null } })).title, 'Kein Internet');
  assert.deepEqual(head(net({ clients: [client('a', -85)], accessPoints: [ap('1', { status: 'offline' })] })),
    { tone: 'bad', title: 'Ein Router antwortet nicht', sub: 'Das Internet läuft trotzdem.' });
  const weak = head(net({ clients: [client('a', -85), client('b', -72)] }));
  assert.deepEqual([weak.tone, weak.title, weak.sub], ['ok', 'Internet und Router laufen', '2 Geräte haben keinen guten Empfang.']);
  assert.equal(head(net({ clients: [client('a', -85)], gateway: { pingMs: 300 } })).title, 'Das Internet reagiert langsam');
  assert.equal(head(net({ noRouters: true })).title, 'Gerade antwortet kein Router');
  const unknown = head(net({ gateway: { wanConnected: undefined, pingMs: undefined } }));
  assert.equal(unknown.tone, 'unknown', 'nothing measured is not "Alles in Ordnung"');
});

test('the page uses no jargon and the same problem number', () => {
  const html = simple(M.MOCK_DATA);
  assert.match(html, /2 Probleme</);
  assert.match(html, /Was ist los\?/);
  assert.match(simple(net({ clients: [client('a', -85)] })), /Keine[^]*Gut zu wissen[^]*keinen guten Empfang/);
  const text = html.replace(/<[^>]*>/g, ' ');
  assert.doesNotMatch(text, /dBm|VLAN|\bCPU\b|\bRAM\b|\bWAN\b|Backhaul|Topologie|\bping\b/i);
});

test('long lists start short, an empty network says so', () => {
  const many = net({ clients: Array.from({ length: 12 }, (_, i) => client(`${i}`, -50)) });
  assert.equal((simple(many).match(/class="simple-device"/g) ?? []).length, 8);
  assert.match(simple(many), /Alle 12 Geräte anzeigen/);
  assert.match(simple(net()), /Gerade ist kein Gerät verbunden/);
});

test('phones: search text of 16 px (no iOS zoom), large targets', () => {
  const css = readFileSync(join(here, 'simple.css'), 'utf8');
  assert.match(css, /\.simple-search input \{[^}]*font-size: 16px/);
  assert.match(css, /\.simple-device summary \{[^}]*min-height: 56px/);
});

// ── Guest Wi-Fi ─────────────────────────────────────────────────────────────

const row = (network, props = {}) => renderToStaticMarkup(React.createElement(M.GuestRow, {
  network: { ssid: 'Beispiel-Gast', active: true, can_show: false, ...network },
  canManage: false, access: null, busy: false, onShow: noop, onHide: noop, onRelease: noop, onWithdraw: noop, ...props,
}));

test('guest Wi-Fi: the QR code only where the backend allows it', () => {
  assert.match(row({ can_show: true }), /QR-Code zeigen/);
  assert.doesNotMatch(row({}), /QR-Code zeigen|QR-Code freigeben/);
  assert.match(row({}), /Administrator kann den QR-Code/);
  assert.match(row({ released: false }, { canManage: true }), /QR-Code freigeben/);
  assert.match(row({ can_show: true, released: true, all_users: true }, { canManage: true }), /checked=""[^]*Freigabe zurücknehmen/);
  assert.deepEqual([true, false, null].map(M.guestState), ['An', 'Ausgeschaltet', 'Zustand unbekannt']);
});

test('guest Wi-Fi: code, name and password only after the tap', () => {
  const access = { ssid: 'Beispiel-Gast', password: 'nur-ein-beispiel', qr: 'WIFI:T:WPA;S:Beispiel-Gast;P:nur-ein-beispiel;;' };
  assert.doesNotMatch(row({ can_show: true }), /<svg|nur-ein-beispiel/);
  const open = row({ can_show: true }, { access });
  assert.match(open, /<svg class="guest-qr"/);
  assert.match(open, /nur-ein-beispiel/);
  assert.match(open, /Ausblenden/);
  assert.match(row({ can_show: true }, { access: { ...access, password: null } }), /das WLAN ist offen/);
  assert.ok(M.HIDE_AFTER_MS <= 120_000);
});

test('guest Wi-Fi: QR code with quiet zone, finder patterns and room for UTF-8', () => {
  const { size, path } = M.qrPath('WIFI:T:WPA;S:Gäste;P:nur-ein-beispiel;;');
  const dark = (x, y) => path.includes(`M${x} ${y}h`);
  assert.ok(path.startsWith('M4 4h'), 'four light modules around');
  for (const [x, y] of [[4, 4], [size - 11, 4], [4, size - 11]]) {
    for (let i = 0; i < 7; i++) assert.ok(dark(x + i, y) && dark(x, y + i));
    assert.ok(!dark(x + 1, y + 1) && dark(x + 3, y + 3));
  }
  assert.ok(M.qrPath(`WIFI:T:WPA;S:${'ä'.repeat(16)};P:${'\\;'.repeat(63)};;`).size > size, 'longest values fit');
});

test('guest Wi-Fi: requests and plain error texts', async () => {
  const calls = [];
  const hass = { callApi: async (...args) => { calls.push(args); return {}; } };
  const api = M.createGuestApi(() => hass);
  await api.list();
  await api.show('Beispiel-Gast');
  await api.release('Beispiel-Gast', { all_users: true });
  await api.withdraw('Beispiel-Gast');
  assert.deepEqual(calls, [
    ['GET', 'openwrt_topology/guest_wifi', undefined],
    ['POST', 'openwrt_topology/guest_wifi/show', { ssid: 'Beispiel-Gast' }],
    ['POST', 'openwrt_topology/guest_wifi/release', { ssid: 'Beispiel-Gast', released: true, all_users: true }],
    ['POST', 'openwrt_topology/guest_wifi/release', { ssid: 'Beispiel-Gast', released: false }],
  ]);
  const refused = M.createGuestApi(() => ({ callApi: async () => { throw { status_code: 409, body: { code: 'home_network', message: 'x' } }; } }));
  await assert.rejects(refused.show('a'), err => /führt ins Heimnetz/.test(M.guestErrorText(err)));
  assert.match(M.guestErrorText(new Error('secret detail')), /^Das hat nicht geklappt/);
});

test('access points raise the same CPU and RAM alerts as the gateway', () => {
  const alerts = M.collectAlerts(net({ accessPoints: [
    ap('busy', { cpuLoad: 97, memUsage: 99 }), ap('calm', { cpuLoad: 10, memUsage: 30 }), ap('unknown'),
  ] }));
  assert.deepEqual(alerts.filter(a => /^ap-(cpu|ram)-high-/.test(a.id)).map(a => a.id).sort(), ['ap-cpu-high-busy', 'ap-ram-high-busy']);
});

test('fit view shows every card and never enlarges', () => {
  const rects = [{ left: 0, top: 0, right: 400, bottom: 300 }, { left: 600, top: 2000, right: 1000, bottom: 2400 }];
  const t = M.fitTransform(rects, 800, 632, 0.15);
  for (const r of rects) {
    assert.ok(r.left * t.zoom + t.x >= 0 && r.right * t.zoom + t.x <= 800);
    assert.ok(r.top * t.zoom + t.y >= 0 && r.bottom * t.zoom + t.y <= 632);
  }
  assert.equal(M.fitTransform([{ left: 0, top: 0, right: 50, bottom: 50 }], 800, 600).zoom, 1);
  assert.equal(M.fitTransform([], 800, 600), null);
});

test('Vorher/Nachher starts with the oldest snapshot against now and names a roamed client', () => {
  const at = Math.floor(Date.now() / 1000);
  const mac = n => `02:00:00:00:00:0${n}`;
  const snap = (ts, macs) => ({ ts, client_count: macs.length, wan_connected: true, clients: macs.map(m => ({ id: m, hostname: `h-${m.slice(-1)}`, ip: '' })) });
  const data = net({
    gateway: { topologySnapshots: [snap(at - 1200, [mac(1), mac(2)]), snap(at - 600, [])] },
    accessPoints: [ap('flur')],
    clients: [client('a', -50, { mac: mac(1), apId: 'flur', isWifiClient: true })],
  });
  const html = renderToStaticMarkup(React.createElement(M.CompareView, { data }));
  assert.match(html, /h-1<\/span><span class="compare-diff__detail">jetzt an AP flur/);
  assert.match(html, /compare-diff__item--removed"><span class="compare-diff__badge">−<\/span><span class="compare-diff__label">h-2/);
  assert.match(html, /<option value="live" selected="">Jetzt \(Live\)/);
});
