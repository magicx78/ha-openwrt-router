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
        "export { internetState, problemRows, foldedProblemRows, routerRows, deviceRows, wifiRows, wifiRowText } from '../cards/cardModel';",
        "export { sharedCauses } from '../sharedCause';",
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
const plainWith = data => M.plainProblems(M.collectProblems(data), data);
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

test('C: with a tariff entered the warning measures against it, each direction alone', () => {
  const line = (tariff, traffic, speed = 1000) => net({ gateway: {
    wanTraffic: traffic, lineTariff: tariff,
    portStats: [{ name: 'wan', role: 'wan', up: true, speed_mbps: speed }],
  } });
  // 100 Mbit/s booked on a gigabit socket: 95 Mbit/s fill the line
  const full = alert(line({ down: 100, up: 40 }, { downstream_bps: 95_000_000, upstream_bps: 1_000_000 }), 'gw-wan-traffic-high');
  assert.equal(full.severity, 'warning');
  assert.equal(full.message, 'Anschluss fast voll: Download 95 von 100 Mbit/s (dein Tarif)');
  // the upload alone fills it too
  assert.equal(
    alert(line({ down: 100, up: 40 }, { downstream_bps: 5_000_000, upstream_bps: 38_000_000 }), 'gw-wan-traffic-high').message,
    'Anschluss fast voll: Upload 38 von 40 Mbit/s (dein Tarif)',
  );
  // below 90 % nothing; a direction without an entry is not judged by the other one
  assert.equal(alert(line({ down: 100, up: 40 }, { downstream_bps: 80_000_000, upstream_bps: 30_000_000 }), 'gw-wan-traffic-high'), undefined);
  assert.equal(alert(line({ down: 100 }, { downstream_bps: 5_000_000, upstream_bps: 60_000_000 }), 'gw-wan-traffic-high'), undefined);
  // without an entry it stays as it was: the socket counts
  assert.equal(alert(line(undefined, { downstream_bps: 95_000_000 }), 'gw-wan-traffic-high'), undefined);
  assert.match(alert(line(undefined, { downstream_bps: 95_000_000 }, 100), 'gw-wan-traffic-high').message, /Buchse/);
  // a tariff above the socket: the socket still warns
  assert.match(alert(line({ down: 1000 }, { downstream_bps: 95_000_000 }, 100), 'gw-wan-traffic-high').message, /Buchse/);
  // the snapshot carries the entry; nothing entered, nothing read
  assert.deepEqual(M.adaptSnapshot(snapshot({ line_tariff: { down_mbit: 100 } })).gateway.lineTariff, { down: 100 });
  assert.equal(M.adaptSnapshot(snapshot({ line_tariff: {} })).gateway.lineTariff, undefined);
  assert.equal(M.adaptSnapshot(snapshot({})).gateway.lineTariff, undefined);
});

test('C: the limit of 90 % counts itself, for the tariff and the socket, in both directions', () => {
  const wan = (gateway, port) => net({ gateway: {
    ...gateway, portStats: port ? [{ name: 'wan', role: 'wan', up: true, speed_mbps: port }] : [],
  } });
  const message = data => alert(data, 'gw-wan-traffic-high')?.message;
  for (const [bps, warns] of [[89_999_999, false], [90_000_000, true], [90_000_001, true]]) {
    for (const [direction, word] of [['downstream_bps', 'Download'], ['upstream_bps', 'Upload']]) {
      const wanTraffic = { downstream_bps: 0, upstream_bps: 0, [direction]: bps };
      const tariff = message(wan({ wanTraffic, lineTariff: { down: 100, up: 100 } }));
      assert.equal(tariff, warns ? `Anschluss fast voll: ${word} 90 von 100 Mbit/s (dein Tarif)` : undefined, `tariff, ${word}, ${bps}`);
      const socket = message(wan({ wanTraffic }, 100));
      assert.equal(!!socket, warns, `socket, ${word}, ${bps}`);
      if (warns) assert.match(socket, /90 von 100 Mbit\/s .*Buchse/);
    }
  }
  // the limit has no exact binary form for most tariffs; whole numbers keep it sharp
  for (const tariff of [16, 35, 50, 175, 250, 1000]) {
    const at = bps => message(wan({ wanTraffic: { upstream_bps: bps }, lineTariff: { up: tariff } }));
    assert.ok(at(tariff * 900_000), `${tariff} Mbit/s`);
    assert.equal(at(tariff * 900_000 - 1), undefined, `${tariff} Mbit/s`);
  }
});

test('C: a line the router reports as down has no current load: the rate is left over', () => {
  const down = (rate, more = {}) => M.adaptSnapshot(snapshot({
    node_status: 'online', wan_connected: false, ping_ms: null, wan_traffic: rate, ...more,
  }));
  const port = { port_stats: [{ name: 'wan', role: 'wan', up: true, speed_mbps: 100 }] };
  for (const rate of [{ downstream_bps: 95_000_000 }, { upstream_bps: 95_000_000 }]) {
    for (const more of [{ line_tariff: { down_mbit: 100, up_mbit: 100 } }, port]) {
      const data = down(rate, more);
      assert.equal(alert(data, 'gw-wan-traffic-high'), undefined);
      // the outage itself is still said, and alone
      assert.ok(M.collectAlerts(data).some(a => a.severity === 'critical'));
      assert.deepEqual(plainWith(data).map(p => p.key), ['noAnswer']);
      assert.doesNotMatch(simple(data), /fast voll/);
      // the same values with the line up do warn
      assert.ok(alert(M.adaptSnapshot(snapshot({ node_status: 'online', wan_connected: true, ping_ms: 10, wan_traffic: rate, ...more })), 'gw-wan-traffic-high'));
    }
  }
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

// ── how old the list of devices is ────────────────────────────────────────
test('the age of the device list is the oldest poll against the snapshot, never the browser clock', () => {
  const at = '2027-01-01T12:00:00+00:00';
  const ago = s => new Date(Date.parse(at) - s * 1000).toISOString();
  assert.match(M.listAge({ timestamp: at, devicesAsOf: ago(20) }), /^Die Router wurden vor weniger als zwei Minuten gefragt\. Wer seitdem kurz weg war/);
  assert.match(M.listAge({ timestamp: at, devicesAsOf: ago(280) }), /^Die Router wurden vor 5 Minuten gefragt\./);
  // nothing known, nothing claimed
  assert.equal(M.listAge({ timestamp: at }), null);
  assert.equal(M.listAge({ timestamp: at, devicesAsOf: 'kaputt' }), null);
  assert.equal(M.listAge({ timestamp: at, devicesAsOf: ago(-600) }), null);
  assert.equal(M.listAge({ timestamp: at, devicesAsOf: ago(20), noRouters: true }), null);
});

test('short losses stand with the device, read from the snapshot', () => {
  assert.equal(M.dropsLabel({}), null);
  assert.equal(M.dropsLabel({ recentDrops: { count: 1, since: '2027-01-01T11:00:00+00:00' } }), 'einmal kurz weg');
  assert.equal(M.dropsLabel({ recentDrops: { count: 4, since: '2027-01-01T11:00:00+00:00' } }), '4-mal kurz weg');
  const snap = {
    ...snapshot({}, { nodes: [
      { id: 'c1', type: 'client', label: 'Tablet', attributes: { mac: '02:00:00:00:00:aa', recent_drops: { count: 3, since: '2027-01-01T11:00:00+00:00' } } },
      { id: 'c2', type: 'client', label: 'Radio', attributes: { mac: '02:00:00:00:00:bb', recent_drops: { count: 0, since: 'x' } } },
    ] }),
    meta: { devices_as_of: '2027-01-01T11:58:00+00:00' },
  };
  const data = M.adaptSnapshot(snap);
  assert.equal(data.devicesAsOf, '2027-01-01T11:58:00+00:00');
  const by = Object.fromEntries(data.clients.map(c => [c.name, c.recentDrops]));
  assert.deepEqual(by.Tablet, { count: 3, since: '2027-01-01T11:00:00+00:00' });
  assert.equal(by.Radio, undefined);
});

// ── one spot behind several routers ──────────────────────────────────────

/** Four routers in a row: gw - 1 - 2 - 3; `down` do not answer. */
const chain = (down, { gateway = {}, switchNodes = [], uplinks = { 1: 'gw', 2: '1', 3: '2' } } = {}) => net({
  gateway,
  accessPoints: ['1', '2', '3'].map(id => ap(id, {
    uplinkTo: uplinks[id], ...(down.includes(id) ? { status: 'offline', stale: true, clientCount: 0 } : {}),
  })),
  switchNodes,
});

test('shared spot: one router down with two behind it is one message, the single ones folded', () => {
  const data = chain(['1', '2', '3']);
  assert.deepEqual(M.sharedCauses(data), [{ id: '1', name: 'AP 1', kind: 'router', behind: [{ id: '2', name: 'AP 2' }, { id: '3', name: 'AP 3' }] }]);
  const problems = M.collectProblems(data);
  const list = M.plainProblems(problems, data);
  assert.equal(list.length, 1);
  const [one] = list;
  assert.equal(one.title, 'Router „AP 1“ antwortet nicht, 2 weitere hängen an ihm');
  assert.equal(one.tone, 'bad');
  assert.deepEqual(one.names, ['AP 2', 'AP 3']);
  assert.deepEqual(one.folded, ['AP 1: antwortet nicht', 'AP 2: antwortet nicht', 'AP 3: antwortet nicht']);
  assert.match(one.advice, /^Wahrscheinlich dieselbe Ursache/);
  // nothing is lost: the entry stands for every counted problem
  assert.equal(one.count, problems.total);
  // one thing to look at, and the page shows the sentence with the single ones folded
  assert.equal(M.todoLine(data, list, 0), 'Bitte sieh dir unten eine Sache an.');
  const html = simple(data);
  assert.match(html, /Router „AP 1“ antwortet nicht, 2 weitere hängen an ihm/);
  assert.match(html, /<details class="simple-problem__single"><summary>Einzelne Meldungen \(3\)<\/summary>/);
  assert.equal(M.headline(data, list).title, 'Router „AP 1“ antwortet nicht, 2 weitere hängen an ihm');
});

test('shared spot: without the topology nothing changes, and unrelated outages stay apart', () => {
  // the old call without data: one group by kind, as before
  const data = chain(['1', '2', '3']);
  const old = M.plainProblems(M.collectProblems(data));
  assert.deepEqual(old.map(p => [p.key, p.title]), [['routerDown', '3 Router antworten nicht']]);
  // two routers on the main router, both down: no common spot among them
  const apart = chain(['1', '2'], { uplinks: { 1: 'gw', 2: 'gw', 3: 'gw' } });
  assert.deepEqual(M.sharedCauses(apart), []);
  assert.deepEqual(plainWith(apart).map(p => p.title), ['2 Router antworten nicht']);
  // the router in the middle answers: the one behind it is an outage of its own
  const gap = chain(['1', '3']);
  assert.deepEqual(M.sharedCauses(gap), []);
  // one alone is never a shared spot
  assert.deepEqual(M.sharedCauses(chain(['3'])), []);
  // a chain and a single one next to it: one shared message, one plain
  const mixed = chain(['1', '2', '3'], { uplinks: { 1: 'gw', 2: '1', 3: 'gw' } });
  assert.deepEqual(plainWith(mixed).map(p => p.title).sort(), ['Ein Router antwortet nicht', 'Router „AP 1“ antwortet nicht, ein weiterer hängt an ihm']);
  assert.equal(plainWith(mixed).reduce((n, p) => n + p.count, 0), M.collectProblems(mixed).total);
});

test('shared spot: the main router and a switch can be the spot', () => {
  const gwDown = chain(['1', '2', '3'], { gateway: { status: 'offline', stale: true, wanConnected: undefined, pingMs: 15 } });
  const [cause] = M.sharedCauses(gwDown);
  assert.deepEqual([cause.id, cause.kind, cause.behind.length], ['gw', 'gateway', 3]);
  const list = plainWith(gwDown);
  assert.equal(list[0].title, 'Der Hauptrouter antwortet nicht, 3 weitere hängen an ihm');
  assert.equal(list.reduce((n, p) => n + p.count, 0), M.collectProblems(gwDown).total);
  // a switch read over SNMP that does not answer, one router behind it is enough
  const onSwitch = { 1: 'sw', 2: 'sw', 3: 'gw' };
  const managed = chain(['1'], { uplinks: onSwitch, switchNodes: [{ id: 'sw', label: 'Keller', apCount: 2, managed: true, reachable: false }] });
  assert.equal(plainWith(managed)[0].title, 'Hinter dem Verteiler „Keller“ antwortet ein Router nicht');
  // the same switch answers: it is not the spot
  const answers = chain(['1', '2'], { uplinks: onSwitch, switchNodes: [{ id: 'sw', label: 'Keller', apCount: 2, managed: true, reachable: true }] });
  assert.deepEqual(M.sharedCauses(answers), []);
  // a switch nobody can ask: only when every router behind it is silent, and at least two
  const guessed = sw => chain(sw, { uplinks: onSwitch, switchNodes: [{ id: 'sw', label: 'Switch an LAN2', apCount: 2 }] });
  assert.equal(plainWith(guessed(['1', '2']))[0].title, 'Hinter dem Verteiler „Switch an LAN2“ antworten 2 Router nicht');
  assert.deepEqual(M.sharedCauses(guessed(['1'])), []);
  // no router at all: nothing is claimed
  assert.deepEqual(M.sharedCauses({ ...chain(['1', '2', '3']), noRouters: true }), []);
});

test('shared spot: the dashboard cards fold the same rows and keep their count', () => {
  const data = chain(['1', '2', '3']);
  const rows = M.problemRows(data);
  const folded = M.foldedProblemRows(data);
  const flat = folded.flatMap(r => [r, ...(r.behind ?? [])]);
  assert.equal(flat.length, rows.length);
  const spot = folded.find(r => r.behind);
  assert.equal(spot.nodeId, '1');
  assert.equal(spot.text, 'Router „AP 1“ antwortet nicht, 2 weitere hängen an ihm');
  assert.deepEqual([...new Set(spot.behind.map(r => r.nodeId))], ['2', '3']);
  // without a shared spot the list is the old one
  const apart = chain(['1', '2'], { uplinks: { 1: 'gw', 2: 'gw', 3: 'gw' } });
  assert.deepEqual(M.foldedProblemRows(apart), M.problemRows(apart));
  // a switch has no row of its own: it gets the head row, nothing is dropped
  const sw = chain(['1', '2'], { uplinks: { 1: 'sw', 2: 'sw', 3: 'gw' }, switchNodes: [{ id: 'sw', label: 'Keller', apCount: 2 }] });
  const swRows = M.foldedProblemRows(sw);
  assert.equal(swRows[0].id, 'shared-sw');
  assert.equal(swRows[0].behind.length, M.problemRows(sw).length);
});

test('shared spot: only an uplink with evidence says that one router hangs on the other', () => {
  // the snapshot as the backend sends it: both do not answer, `link` is the edge between them
  const home = link => M.adaptSnapshot({
    ...snapshot({}),
    nodes: [{ id: 'gw', type: 'router', role: 'gateway', label: 'Router Test', attributes: { node_status: 'offline' } }, { id: 'ap', type: 'router', role: 'ap', label: 'AP Test', attributes: { node_status: 'offline' } }],
    edges: link ? [{ id: 'link', from: 'gw', to: 'ap', attributes: {}, ...link }] : [],
  });
  const says = data => ({
    simple: plainWith(data).map(p => p.title),
    cards: M.foldedProblemRows(data).map(r => r.text),
    place: M.routerRows(data).find(r => r.id === 'ap').uplink,
  });
  const unproven = {
    'no edge': null,
    'direction unknown': { relationship: 'router_uplink', attributes: { direction_known: false } },
    'only the same subnet': { relationship: 'mesh_member', attributes: { inference_source: 'subnet_fallback' } },
  };
  for (const [name, link] of Object.entries(unproven)) {
    const data = home(link);
    // drawn at the main router, but marked as a guess
    assert.equal(data.accessPoints[0].uplinkTo, 'gw', name);
    assert.ok(data.accessPoints[0].uplinkGuess, name);
    assert.deepEqual(M.sharedCauses(data), [], name);
    const { simple: titles, cards, place } = says(data);
    assert.ok(titles.every(t => !/h(ä|a)ng/.test(t)), `${name}: ${titles}`);
    assert.deepEqual(cards, M.problemRows(data).map(r => r.text), name);
    assert.equal(place, undefined, name);
    assert.doesNotMatch(simple(data), /hängt an ihm|dieselbe Ursache/, name);
    // both outages are still there
    assert.equal(plainWith(data).reduce((n, p) => n + p.count, 0), M.collectProblems(data).total, name);
  }
  // the control: with a proven direction it is one message in both views
  const known = home({ relationship: 'router_uplink', attributes: { direction_known: true } });
  assert.equal(known.accessPoints[0].uplinkGuess, undefined);
  assert.deepEqual(M.sharedCauses(known).map(c => [c.id, c.behind.map(b => b.id)]), [['gw', ['ap']]]);
  const { simple: titles, cards, place } = says(known);
  assert.deepEqual(titles, ['Der Hauptrouter antwortet nicht, ein weiterer hängt an ihm']);
  assert.ok(cards.includes('Der Hauptrouter antwortet nicht, ein weiterer hängt an ihm'));
  assert.equal(place, 'Kabel an Router Test');
  // a chain stops where the evidence stops: the lower pair is one message, the main router another
  const data = chain(['1', '2', '3'], { gateway: { status: 'offline', stale: true, wanConnected: undefined } });
  data.accessPoints[0].uplinkGuess = 'none';
  assert.deepEqual(M.sharedCauses(data).map(c => [c.id, c.behind.length]), [['1', 2]]);
});
