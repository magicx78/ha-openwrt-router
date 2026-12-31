// What the panel may claim: router poll, WAN and Internet apart (A), old client
// data (B), device count is no load (C). node:test, model and markup on the server.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/status-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './simpleModel';",
        "export { SimpleView } from './SimpleView';",
        "export { collectProblems, collectAlerts } from '../useAlerts';",
        "export { adaptSnapshot } from '../api';",
        "export { internetState, problemRows, routerRows, deviceRows, wifiRows, wifiRowText } from '../cards/cardModel';",
        "export { AlertsView } from '../components/AlertsView';",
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
  id, name: `Gerät ${id}`, hostname: `host-${id}`, ip: '192.0.2.50', mac: `02:00:00:00:00:${id.padStart(2, '0')}`, apId: 'gw',
  category: 'other', signal, band: '2.4 GHz', status: signal < -70 ? 'warning' : 'online', ...extra,
});
const ap = (id, extra = {}) => ({
  id, name: `AP ${id}`, model: 'Test', ip: '192.0.2.2', uplinkType: 'wired', uplinkTo: 'gw', clientCount: 0,
  backhaulSignal: -50, status: 'online', ...extra,
});
const net = ({ gateway = {}, accessPoints = [], clients = [], ...rest } = {}) => ({
  timestamp: '2026-12-30T10:00:00Z',
  gateway: { id: 'gw', name: 'Router Test', model: 'Test', ip: '192.0.2.1', wanIp: '', uptime: '', status: 'online', wanConnected: true, pingMs: 12, ...gateway },
  accessPoints, clients, switchNodes: [], ...rest,
});
const plain = data => M.plainProblems(M.collectProblems(data));
const head = data => M.headline(data, plain(data));
const simple = data => renderToStaticMarkup(React.createElement(M.SimpleView, { data, onViewChange: noop, onOpenExpert: noop }));
const alert = (data, id) => M.collectAlerts(data).find(a => a.id === id);

/** The backend's snapshot of one gateway, as topology_mesh.py sends it. */
const snapshot = (attributes, more = {}) => ({
  generated_at: '2026-12-30T10:00:00Z', edges: [], interfaces: [], clients: [], meta: {},
  nodes: [{ id: 'gw', type: 'router', label: 'Router Test', attributes: { role: 'gateway', ...attributes } }, ...(more.nodes ?? [])],
  ...(more.clients ? { clients: more.clients } : {}),
});

const UNCHECKED = 'Home Assistant erreicht den Hauptrouter gerade nicht. Der Internetzugang ist ungeprüft.';

// ── A: router poll, WAN and Internet ─────────────────────────────────────

test('A: a failed poll of the main router says nothing about the Internet', () => {
  const data = M.adaptSnapshot(snapshot({
    node_status: 'offline', wan_connected: true, ping_ms: 14, ping_stale: true, cpu_usage: 97, mem_usage: 96,
    wan_traffic: { downstream_bps: 950_000_000 },
  }));
  const gw = data.gateway;
  // old readings are no current ones
  assert.equal(gw.stale, true);
  assert.equal(gw.pingMs, undefined);
  assert.equal(gw.lastPingMs, 14, 'the old value stays for "zuletzt"');
  assert.equal(gw.cpuLoad, undefined);
  assert.equal(gw.memUsage, undefined);
  assert.equal(gw.wanConnected, undefined);
  assert.equal(gw.wanTraffic, undefined);

  const alerts = M.collectAlerts(data);
  assert.deepEqual(alerts.map(a => a.id), ['gw-wan-offline'], 'the id stays; no CPU, RAM, ping or traffic alert from old values');
  assert.equal(alerts[0].message, UNCHECKED);
  assert.doesNotMatch(alerts[0].message, /kein Internet/);

  const info = M.internetInfo(data);
  assert.deepEqual([info.tone, info.label, info.detail], ['unknown', 'Ungeprüft', UNCHECKED]);
  assert.equal(M.internetState(data).detail, UNCHECKED, 'the dashboard cards say the same');
  assert.equal(M.problemRows(data)[0].text, 'Home Assistant erreicht den Hauptrouter gerade nicht');
  const h = head(data);
  assert.deepEqual([h.tone, h.title, h.sub], ['bad', 'Der Hauptrouter antwortet nicht', UNCHECKED]);
  assert.equal(M.todoLine(data, plain(data), 0), 'Bitte sieh dir unten eine Sache an.');
});

test('A: a current answer measured from elsewhere stays visible', () => {
  const data = M.adaptSnapshot(snapshot({ node_status: 'offline', ping_ms: 21, ping_source: 'fleet' }));
  assert.equal(data.gateway.pingMs, 21);
  const info = M.internetInfo(data);
  assert.equal(info.tone, 'ok');
  assert.equal(info.label, 'Internet läuft');
  assert.match(info.detail, /Home Assistant bekommt Antwort aus dem Internet/);
  assert.match(alert(data, 'gw-wan-offline').message, /erreicht den Hauptrouter gerade nicht\. .*bekommt aber Antwort/);
  // old uptime is no current value
  assert.equal(M.adaptSnapshot(snapshot({ node_status: 'offline', uptime: 86400 })).gateway.uptime, '');
  // tested without an answer is not "unchecked"
  const silent = M.adaptSnapshot(snapshot({ node_status: 'offline', ping_ms: null, ping_source: 'home_assistant' }));
  assert.match(alert(silent, 'gw-wan-offline').message, /bekommt keine Antwort/);
  // no answer from elsewhere either: that is a measurement, not "unchecked"
  const dead = M.adaptSnapshot(snapshot({ node_status: 'offline', ping_ms: null, ping_source: 'fleet' }));
  assert.equal(M.internetInfo(dead).label, 'Antwortet nicht');
});

test('A: advice for an unreachable main router starts with a safe check, never with the plug', () => {
  const p = plain(net({ gateway: { status: 'offline', pingMs: undefined } })).find(x => x.key === 'gatewayDown');
  assert.doesNotMatch(p.advice, /Stecker ziehen/);
  assert.match(p.advice, /Update/);
  assert.match(p.advice, /Mein Internet geht nicht/);
});

test('A: a pending test is no all-clear', () => {
  const data = net({ gateway: { wanConnected: true, pingMs: undefined } });
  const info = M.internetInfo(data);
  assert.equal(info.tone, 'unknown');
  assert.equal(info.label, 'Wird geprüft');
  assert.notEqual(head(data).title, 'Alles in Ordnung');
  assert.equal(M.todoLine(data, plain(data), 0), null, 'never "Du musst nichts tun." before the test');
  assert.equal(M.collectAlerts(data).length, 0, 'and no alarm either');
});

test('A: no answer while data flows names the measuring point, not the line', () => {
  const quiet = net({ gateway: { pingMs: null } });
  assert.equal(plain(quiet)[0].key, 'noAnswer');
  const busy = net({ gateway: { pingMs: null, wanTraffic: { downstream_bps: 4_000_000, upstream_bps: 300_000 } } });
  const a = alert(busy, 'gw-ping-null');
  assert.ok(a, 'the id stays');
  assert.match(a.message, /Daten fließen/);
  const p = plain(busy)[0];
  assert.equal(p.key, 'answerless');
  assert.doesNotMatch(p.advice, /Modem|neu/);
  const info = M.internetInfo(busy);
  assert.equal(info.tone, 'warn');
  assert.equal(info.label, 'Test ohne Antwort');
});

test('A (Q4): a line the router reports as down is as bad in the alarm list and the cards as in "Einfach"', () => {
  const aps = ['1', '2', '3'].map(id => ap(id));
  const down = net({ gateway: { wanConnected: false, pingMs: null }, accessPoints: aps });
  assert.equal(M.internetInfo(down).tone, 'bad');
  const a = alert(down, 'gw-ping-null');
  assert.ok(a, 'the id stays');
  assert.equal(a.severity, 'critical');
  assert.match(a.message, /keine Verbindung zum Anbieter/);
  assert.equal(plain(down)[0].tone, 'bad');
  assert.deepEqual(M.problemRows(down).map(r => [r.id, r.level]), [['gw-ping-null', 'bad']]);
  // counters on a dead line are no sign of life: "Einfach" says "Kein Internet", so does the rule
  const counted = net({ gateway: { wanConnected: false, pingMs: null, wanTraffic: { downstream_bps: 4_000_000 } }, accessPoints: aps });
  assert.equal(M.internetInfo(counted).label, 'Kein Internet');
  assert.equal(alert(counted, 'gw-ping-null').variant, undefined);
  assert.equal(plain(counted)[0].key, 'noAnswer');
  // a line that is up, or unknown, keeps the warning
  for (const wanConnected of [true, undefined]) {
    assert.equal(alert(net({ gateway: { wanConnected, pingMs: null } }), 'gw-ping-null').severity, 'warning');
  }
  // an answer beats the flag: no alarm at all
  assert.equal(M.collectAlerts(net({ gateway: { wanConnected: false, pingMs: 12 } })).length, 0);
});

test('A: an answer beats the WAN flag; nothing known stays unknown', () => {
  assert.equal(M.internetInfo(net({ gateway: { wanConnected: false, pingMs: 12 } })).label, 'Internet läuft');
  assert.equal(M.internetInfo(net({ gateway: { wanConnected: false, pingMs: null } })).label, 'Kein Internet');
  const none = net({ gateway: { wanConnected: undefined, pingMs: undefined } });
  assert.equal(M.internetInfo(none).tone, 'unknown');
  assert.equal(M.todoLine(none, [], 0), null);
  assert.equal(M.internetInfo(net({ noRouters: true })).tone, 'unknown');
});

test('A: an access point that does not answer loses its old load values', () => {
  const data = M.adaptSnapshot(snapshot({ node_status: 'online', ping_ms: 12, wan_connected: true }, {
    nodes: [{ id: 'ap1', type: 'router', label: 'AP 1', attributes: { role: 'ap', node_status: 'offline', cpu_usage: 99, mem_usage: 99 } }],
  }));
  const one = data.accessPoints[0];
  assert.deepEqual([one.status, one.cpuLoad, one.memUsage], ['offline', undefined, undefined]);
});

// ── B: old client data ───────────────────────────────────────────────────

const esp = () => client('7', -87, { name: 'ESP32 Garage', apId: 'a', stale: true });
const outage = () => net({ accessPoints: [ap('a', { status: 'offline', clientCount: 1 })], clients: [esp(), client('1', -50)] });

test('B: an old reading raises no current signal warning', () => {
  const data = outage();
  assert.equal(M.receptionOf(esp()), null);
  assert.equal(M.presenceOf(esp()), 'lastSeen');
  assert.equal(M.presenceOf(client('1', -50)), 'confirmed');
  assert.equal(alert(data, 'client-signal-poor-7'), undefined);
  const p = M.collectProblems(data);
  assert.deepEqual(p.hintClients, []);
  assert.deepEqual(p.statusClients, []);
  assert.ok(!plain(data).some(x => x.key === 'reception'));
  // the same client, confirmed right now, still gets its hint
  assert.ok(alert(net({ clients: [client('7', -87)] }), 'client-signal-poor-7'));
});

test('B: confirmed, last seen and unknown are counted apart', () => {
  const data = outage();
  assert.deepEqual(M.deviceCounts(data), { confirmed: 1, lastSeen: 1, known: true });
  assert.equal(M.devicesLabel(data), '1 verbunden, 1 zuletzt gesehen');
  assert.equal(M.devicesLabel(net({ clients: [client('1', -50)] })), '1 verbunden');
  assert.equal(M.devicesLabel(net({ noRouters: true })), 'Unbekannt');
  const rows = M.routerList(data);
  assert.deepEqual(rows.map(r => [r.id, r.devices, r.lastSeen]), [['gw', 1, 0], ['a', 0, 1]]);
  const card = M.routerRows(data);
  assert.deepEqual(card.map(r => [r.id, r.devices]), [['gw', 1], ['a', 0]], 'the dashboard cards count the same way');
});

test('B: the view "Einfach" keeps the old record findable and marks it', () => {
  const html = simple(outage());
  assert.match(html, /1 verbunden, 1 zuletzt gesehen/);
  assert.match(html, /ESP32 Garage/);
  assert.match(html, /zuletzt gesehen, Router antwortet nicht/);
  assert.doesNotMatch(html, /2 verbunden/);
  assert.deepEqual(M.findDevices(outage().clients, 'esp32').map(c => c.name), ['ESP32 Garage']);
  // confirmed devices come before old records
  assert.deepEqual(M.findDevices(outage().clients, '').map(c => c.id), ['1', '7']);
});

// ── C: many devices are no proof of load ─────────────────────────────────

test('C: the number of devices alone is a neutral hint', () => {
  const iot = net({ accessPoints: [ap('a', { clientCount: 31 })] });
  const a = alert(iot, 'ap-overloaded-a');
  assert.ok(a, 'the id stays');
  assert.equal(a.severity, 'info');
  assert.doesNotMatch(a.message, /überlastet/);
  assert.match(a.message, /31 Geräte/);
  const p = M.collectProblems(iot);
  assert.equal(p.total, 0, 'a hint is never counted as a problem');
  assert.equal(head(iot).title, 'Alles in Ordnung');
  // eight clients, however busy, never trip the device count
  assert.equal(alert(net({ accessPoints: [ap('a', { clientCount: 8 })] }), 'ap-overloaded-a'), undefined);
});

test('C: measured load warns, whatever the number of devices', () => {
  const eight = net({ accessPoints: [ap('a', { clientCount: 8, cpuLoad: 96 })] });
  assert.equal(alert(eight, 'ap-cpu-high-a').severity, 'warning');
  assert.equal(alert(eight, 'ap-overloaded-a'), undefined);
});

test('C: the WAN limit follows the speed of the socket, not a fixed 900 Mbit/s', () => {
  const wan = (speed, bps) => net({ gateway: {
    wanTraffic: { downstream_bps: bps },
    portStats: speed === null ? [] : [{ name: 'wan', role: 'wan', up: true, speed_mbps: speed }],
  } });
  // 95 Mbit/s fill a 100 Mbit/s socket
  const small = alert(wan(100, 95_000_000), 'gw-wan-traffic-high');
  assert.equal(small.severity, 'warning');
  assert.match(small.message, /95 von 100 Mbit\/s/);
  assert.match(small.message, /Buchse/);
  // 950 Mbit/s are little on 2.5 Gbit/s
  assert.equal(alert(wan(2500, 950_000_000), 'gw-wan-traffic-high'), undefined);
  assert.equal(alert(wan(1000, 950_000_000), 'gw-wan-traffic-high').severity, 'warning');
  // socket speed unknown: nothing to compare with, no warning
  assert.equal(alert(wan(null, 950_000_000), 'gw-wan-traffic-high'), undefined);
});

// ── Q4: four routers, every view tells the same story ────────────────────

test('Q4: four routers: "Einfach", the cards and the alarm list agree in every outage, and after it', () => {
  const home = [{ ssid: 'Haus', band: '5 GHz', channel: 36 }, { ssid: 'Gast', band: '5 GHz', channel: 36, off: true }];
  const fleet = ({ gateway = {}, down = [] } = {}) => net({
    gateway: { ssids: home, ...gateway },
    accessPoints: ['1', '2', '3'].map(id => ap(id, {
      ssids: home.map(s => ({ ...s })),
      ...(down.includes(id) ? { status: 'offline', stale: true, cpuLoad: undefined, clientCount: 0 } : {}),
    })),
    clients: ['1', '2', '3'].map(id => client(id, -55, { apId: id, ...(down.includes(id) ? { stale: true } : {}) })),
  });
  const story = data => {
    const rows = M.problemRows(data);
    const worst = rows.some(r => r.level === 'bad') ? 'bad' : rows.length ? 'warn' : 'ok';
    const haus = M.wifiRows(data).find(w => w.ssid === 'Haus');
    const gast = M.wifiRows(data).find(w => w.ssid === 'Gast');
    return {
      simple: M.internetInfo(data).tone, card: M.internetState(data).level, alarms: worst, head: head(data).tone,
      wifi: M.wifiInfo(data).label, haus: M.wifiRowText(haus), gast: M.wifiRowText(gast),
    };
  };
  const normal = { simple: 'ok', card: 'ok', alarms: 'ok', head: 'ok', wifi: 'WLAN läuft', haus: '4 Router · 5 GHz', gast: 'ausgeschaltet' };
  assert.deepEqual(story(fleet()), normal);
  // one access point does not answer: the Internet is fine, its Wi-Fi is unknown
  assert.deepEqual(story(fleet({ down: ['2'] })), {
    ...normal, alarms: 'bad', head: 'bad', wifi: 'An 3 von 4 Routern', haus: '3 Router · 1 antwortet nicht · 5 GHz',
  });
  // the main router does not answer, Home Assistant still gets an answer
  const silent = { status: 'offline', stale: true, wanConnected: undefined };
  assert.deepEqual(story(fleet({ gateway: { ...silent, pingMs: 15 } })), {
    ...normal, alarms: 'bad', head: 'bad', wifi: 'An 3 von 4 Routern', haus: '3 Router · 1 antwortet nicht · 5 GHz',
  });
  // ... and no current test: nobody claims the Internet works or is gone
  const unchecked = story(fleet({ gateway: { ...silent, pingMs: undefined } }));
  assert.deepEqual([unchecked.simple, unchecked.card, unchecked.alarms], ['unknown', 'unknown', 'bad']);
  // the router reports the line as down: bad everywhere, the Wi-Fi is untouched
  assert.deepEqual(story(fleet({ gateway: { wanConnected: false, pingMs: null } })), { ...normal, simple: 'bad', card: 'bad', alarms: 'bad', head: 'bad' });
  // everything is back: exactly the first story again
  assert.deepEqual(story(fleet()), normal);
});
