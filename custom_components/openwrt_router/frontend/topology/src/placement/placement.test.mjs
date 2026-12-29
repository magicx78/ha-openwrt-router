// Walk with a phone: words, advice, rows and requests (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/placement-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from './PlacementCard'; export * from './placementModel'; export * from './placementApi'; export * from './walkStore'; export * from './tempo'; export * from './TempoPanel';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const noop = () => {};
const html = (component, props) => renderToStaticMarkup(React.createElement(component, props));
const room = (id, signal, extra = {}) => ({
  id, name: id, signal, quality: signal >= -65 ? 'good' : signal >= -75 ? 'fair' : 'poor',
  router: 'Gateway', band: '5g', at: 1, confirmed: true, better: null, near: null, ...extra,
});
const device = (mac, name, extra = {}) => ({ mac, name, vendor: null, private: true, router: 'Gateway', quality: 'good', group: 'carried', ...extra });
const home = (extra = {}) => ({ device: 'm1', devices: [device('m1', 'Handy')], areas: ['Bad'], routers: 2, rooms: [], advice: [], ...extra });
const api = { load: async () => home(), sample: noop, keep: noop, near: noop, remove: noop };
const card = (data, expert = false) => html(M.PlacementCard, { api, initial: data, expert });

test('only something to do asks for attention', () => {
  assert.equal(M.placementHead(home()).tone, 'unknown');
  const weak = home({ rooms: [room('Bad', -80)], advice: [{ kind: 'place_between', rooms: ['Bad'], place: null, router: 'Gateway' }] });
  assert.equal(M.placementHead(weak).tone, 'warn');
  assert.match(M.placementHead(weak).title, /in 1 Raum/);
  const again = home({ rooms: [room('Bad', -80)], advice: [{ kind: 'recheck', rooms: ['Bad'], place: null, router: null }] });
  assert.equal(M.placementHead(again).tone, 'unknown');
  assert.equal(M.placementHead(home({ rooms: [room('Bad', -70)] })).tone, 'ok');
});

test('advice names the rooms and never a new router before measuring again', () => {
  const rooms = [room('Flur', -66), room('Bad', -80), room('Keller', -85)];
  const into = M.adviceText({ kind: 'place_in', rooms: ['Bad', 'Keller'], place: 'Flur', router: 'Gateway' }, rooms);
  assert.match(into.title, /Weiterer Router am besten hier: Flur/);
  assert.match(into.text, /Bad und Keller/);
  assert.match(M.adviceText({ kind: 'place_between', rooms: ['Bad'], place: null, router: 'Gateway' }, rooms).title, /zwischen „Gateway“ und Bad/);
  const again = M.adviceText({ kind: 'recheck', rooms: ['Bad'], place: null, router: null }, [room('Bad', -80, { better: 'Dach' })]);
  assert.match(again.text, /„Dach“/);
  assert.doesNotMatch(again.title + again.text, /Weiterer Router/);
});

test('the neighbour question comes only for a confirmed weak room', () => {
  const rooms = [room('Flur', -66), room('Bad', -80), room('Keller', -85)];
  const row = r => html(M.RoomRow, { room: r, rooms, expert: false, busy: false, onNear: noop, onRemove: noop });
  assert.match(row(rooms[1]), /direkt daneben[^]*Flur/);
  assert.doesNotMatch(row(rooms[1]), /Keller/);
  assert.doesNotMatch(row(rooms[0]), /direkt daneben/);
  assert.doesNotMatch(row({ ...rooms[1], confirmed: false }), /direkt daneben/);
});

test('an old or missing level is never shown as one', () => {
  const live = sample => html(M.LiveLevel, { sample, expert: true });
  assert.match(live({ status: 'ok', signal: -80, quality: 'poor', router: 'Gateway', band: '5g', samples: 1, needed: 6 }), /Empfang schwach[^]*-80 dBm/);
  for (const sample of [null, { status: 'stale', signal: -50, quality: 'good', samples: 0, needed: 6 }, { status: 'not_found', samples: 0, needed: 6 }]) {
    assert.match(live(sample), /Kein aktueller Messwert/);
    assert.doesNotMatch(live(sample), /dBm|Empfang gut/);
  }
});

test('"Einfach" has no dBm, "Experte" has', () => {
  const data = home({ rooms: [room('Bad', -80)], advice: [{ kind: 'place_between', rooms: ['Bad'], place: null, router: 'Gateway' }] });
  assert.doesNotMatch(card(data), /dBm|GHz/);
  assert.match(card(data, true), /-80 dBm · 5 GHz/);
  assert.match(card(home()), /Rundgang starten/);
});

test('requests go to the placement routes', async () => {
  const calls = [];
  const client = M.createPlacementApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await client.load();
  await client.find();
  await client.sample('m1', true);
  await client.keep('m1', 'Bad', { speed_mbps: 210, ping_ms: 4, jitter_ms: null });
  await client.address('192.0.2.7');
  await client.unsteady('m1', 'Laube');
  await client.near('a', null);
  await client.remove(null);
  assert.deepEqual(calls.map(c => c.slice(0, 3)), [
    ['GET', 'openwrt_router/placement', undefined],
    ['POST', 'openwrt_router/placement/find', {}],
    ['POST', 'openwrt_router/placement/sample', { mac: 'm1', restart: true }],
    ['POST', 'openwrt_router/placement/room', { mac: 'm1', name: 'Bad', speed_mbps: 210, ping_ms: 4, jitter_ms: null }],
    ['POST', 'openwrt_router/placement/address', { address: '192.0.2.7' }],
    ['POST', 'openwrt_router/placement/room', { mac: 'm1', name: 'Laube', unsteady: true }],
    ['POST', 'openwrt_router/placement/near', { id: 'a', near: null }],
    ['POST', 'openwrt_router/placement/remove', { id: null }],
  ]);
});

test('the phone is found without knowing its address: phones first, the rest folded away', () => {
  const devices = [
    device('02:00:00:00:00:21', 'iPhone', { group: 'likely' }),
    device('02:00:00:00:00:22', 'iPhone', { group: 'likely', router: 'Dach', quality: 'poor' }),
    device('02:00:00:00:00:23', null),
    device('00:00:5e:00:53:01', 'Lampe', { group: 'other', private: false }),
  ];
  const picker = extra => html(M.DevicePicker, { devices, found: null, finding: false, onFind: noop, onChoose: noop, onEnter: noop, ...extra });
  const page = picker();
  assert.match(page, /iPhone<[^]*am Router Gateway, Empfang gut[^]*iPhone<[^]*am Router Dach, Empfang schwach[^]*Gerät ohne Namen \(…00:23\)[^]*<details[^]*Lampe/);
  assert.doesNotMatch(page, /02:00:00|<select|Privat-MAC/);
  assert.match(page, /Mein Handy suchen/);
  assert.match(picker({ finding: true }), /disabled=""[^>]*>Wird gesucht/);
  const found = { devices: [device('02:00:00:00:00:23', null, { joined_s: 7 })], unreadable: 0 };
  assert.match(picker({ found }), /gerade neu verbunden[^]*seit 7 Sekunden/);
  assert.match(picker({ found: { devices: [], unreadable: 0 } }), /warte 5 Sekunden/);
  assert.match(picker({ found: { devices: [], unreadable: 1 } }), /mindestens ein Router antwortet nicht/);
});

test('the walk says plainly that only a kept room counts', () => {
  assert.match(M.keptText([], [], true), /Noch nichts gespeichert[^]*Raum messen und speichern/);
  assert.match(M.keptText([], [], false), /kein Raum gespeichert/);
  assert.match(M.keptText(['Flur', 'bad'], [room('Bad', -80)], true), /Gespeichert: bad, Empfang schwach/);
  assert.match(M.keptText(['Bad'], [room('Bad', -80)], false), /1 Raum gemessen/);
  assert.match(M.keptText(['Bad', 'Flur'], [], false), /2 Räume gemessen/);
  const line = kept => html(M.KeptLine, { kept, rooms: [], walking: true });
  assert.match(line([]), /place-kept--none/);
  assert.doesNotMatch(line(['Bad']), /place-kept--none/);
  // Before the first walk there is nothing to report.
  assert.doesNotMatch(card(home()), /place-kept/);
});

test('a room without steady Wi-Fi is a result in words, not a number', () => {
  const lost = room('Laube', -100, { quality: 'poor', lost: true, router: '' });
  const data = home({ rooms: [lost], advice: [{ kind: 'place_near', rooms: ['Laube'], place: null, router: null }] });
  assert.match(card(data), /Kein stabiles WLAN: Laube/);
  assert.doesNotMatch(card(data, true), /-100/);
  assert.equal(M.placementHead(data).tone, 'warn');
});

test('a walk survives a reload, an old or broken one does not come back', () => {
  const mem = new Map();
  const s = { getItem: k => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v), removeItem: k => mem.delete(k) };
  const walk = { mac: 'm1', until: 5000, room: 'Bad', pending: ['Laube'], kept: ['Flur'] };
  M.saveWalk(walk, s);
  assert.deepEqual(M.loadWalk(1000, s), walk);
  assert.equal(M.loadWalk(5000, s), null);
  M.saveWalk(null, s);
  assert.equal(M.loadWalk(1000, s), null);
  for (const bad of ['{', '[]', '{"until":"x"}', '{"until":99999999999}']) {
    mem.set(M.WALK_KEY, bad);
    assert.equal(M.loadWalk(1000, s), null);
  }
});

test('a request without an answer ends by itself', async () => {
  await assert.rejects(M.withTimeout(new Promise(() => {}), 5), err => err.status === null);
  assert.equal(await M.withTimeout(Promise.resolve(1), 5), 1);
});

test('answer time, jitter and speed from timed requests', async () => {
  const times = [90, 4, 6, 4, 8, 4];
  const sizes = [];
  const slow = { timed: async bytes => { sizes.push(bytes); return bytes === 1 ? { bytes, ms: times.shift() } : { bytes, ms: 104 }; } };
  const point = await M.probe(slow, 1_000_000, 0);
  // The first answer (90 ms: the phone's radio was asleep) does not count.
  assert.deepEqual([point.ping, point.jitter, point.speed], [4, 3, 80]);
  assert.equal(sizes.length, 7);
  const gone = await M.probe({ timed: async () => { throw new Error('gone'); } }, 1, 0);
  assert.deepEqual([gone.ping, gone.jitter, gone.speed], [null, null, null]);
  assert.equal(M.speedOf(100, 50, 1), null);
  // A late ping never makes a download look endlessly fast.
  assert.equal(M.speedOf(1_000_000, 90, 89), 266.7);
});

test('a download stays short and within the limit at any speed', () => {
  assert.equal(M.nextSize(80, 1), 2_500_000);
  assert.equal(M.nextSize(900, 1), M.MAX_BYTES);
  assert.equal(M.nextSize(0.5, M.MAX_BYTES), M.MIN_BYTES);
  assert.equal(M.nextSize(null, M.MAX_BYTES), M.MAX_BYTES / 2);
});

test('a room gets the medians of its own time only', () => {
  const at = (t, speed, ping = 5) => ({ at: t, speed, ping, jitter: 1 });
  assert.deepEqual(M.tempoSince([at(1, 900), at(10, 100), at(11, 120), at(12, null, null)], 10), { speed_mbps: 110, ping_ms: 5, jitter_ms: 1 });
  assert.deepEqual(M.tempoSince([at(1, 900)], 10), { speed_mbps: null, ping_ms: null, jitter_ms: null });
});

test('the chart shows one minute and leaves gaps open', () => {
  const p = (at, speed) => ({ at, speed, ping: 5, jitter: 1 });
  const { lines, top } = M.chartLines([p(-1, 900), p(30_000, 100), p(40_000, null), p(60_000, 150)], 'speed', 60_000, 300, 100);
  assert.deepEqual([lines, top], [[['150.0,50.0'], ['300.0,25.0']], 200]);
  assert.deepEqual([M.niceTop([]), M.niceTop([3]), M.niceTop([301]), M.niceTop([1000])], [1, 5, 500, 1000]);
});

test('nothing is timed over the mobile network, and the panel says so', () => {
  const points = [{ at: 1000, speed: 210.4, ping: 3.2, jitter: 1.1 }];
  const panel = extra => html(M.TempoPanel, { points, on: true, ready: true, onToggle: noop, now: 1000, ...extra });
  assert.match(panel(), /210 Mbit\/s[^]*3,2 ms[^]*1,1 ms/);
  assert.match(panel({ ready: false }), /Pause[^]*keine mobilen Daten/);
  assert.doesNotMatch(panel({ ready: false }), /210 Mbit/);
  assert.doesNotMatch(panel({ on: false }), /Durchsatz/);
  assert.equal(M.loadTempoOn('beispiel.ui.nabu.casa'), false);
  assert.equal(M.loadTempoOn('192.0.2.1'), true);
});

test('Wi-Fi, router and link rate are named while walking', () => {
  const live = extra => html(M.LiveLevel, { sample: { status: 'ok', signal: -50, quality: 'good', router: 'Gateway', band: '5g', samples: 1, needed: 6, ...extra }, expert: false });
  assert.match(live({ ssid: 'Beispiel', down_mbps: 866, up_mbps: 780 }), /Gateway[^]*WLAN: Beispiel[^]*866 Mbit\/s zum Handy, 780 Mbit\/s zurück/);
  assert.doesNotMatch(live({ ssid: null, down_mbps: null, up_mbps: null }), /Mbit|WLAN:/);
});

test('the phone can be typed in, errors say what to do', () => {
  assert.match(html(M.AddressForm, { onEnter: noop }), /Von Hand eintragen[^]*IP-Adresse/);
  assert.match(M.addressError(400), /keine gültige Adresse/);
  assert.match(M.addressError(404), /kennt kein Router/);
});

test('measuring a room again shows before and after', () => {
  const before = { signal: -80, quality: 'poor', router: 'Gateway', band: '5g', at: 1, lost: false, speed_mbps: 31.4, ping_ms: 14 };
  const now = room('Bad', -60, { speed_mbps: 210, ping_ms: 4, before, change: 'better' });
  assert.match(card(home({ rooms: [now] })), /210 Mbit\/s · 4 ms[^]*Besser als vorher[^]*Empfang schwach · Gateway · 31 Mbit\/s · 14 ms/);
  assert.doesNotMatch(card(home({ rooms: [now] })), /dBm/);
  assert.match(card(home({ rooms: [now] }), true), /-80 dBm/);
  assert.equal(M.changeText(room('Bad', -60), true), null);
});
