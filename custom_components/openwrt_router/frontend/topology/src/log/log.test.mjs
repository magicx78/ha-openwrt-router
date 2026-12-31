// The log page: what is asked, said, searched and saved (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/log-test/bundle.mjs');
const NOW = Date.UTC(2026, 11, 30, 12);

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ['./logModel', './logMock', './HappenedCard', './LogView', './LogSettingsPanel', './LogTab', '../utils/csv'].map(f => `export * from '${f}';`).join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

let n = 0;
const entry = (source, code, more = {}) => M.parseEntry({
  id: `m${++n}`, ts: NOW / 1000 - 60 * n, source, kind: 'x', group: 'log', severity: 'info', router_name: 'Gateway', title_key: `${source}.${code}`, code, ...more,
});
const html = (type, props) => renderToStaticMarkup(React.createElement(type, props));
const question = more => ({ ...M.DEFAULT_QUERY, ...more });
const asked = (more, cursor) => new URLSearchParams(M.queryString(question(more), NOW, 50, cursor));

test('the question names only what was chosen, and an older page keeps the window', () => {
  const plain = asked({});
  assert.deepEqual([...plain.keys()], ['from', 'until', 'limit']);
  assert.equal(plain.get('until') - plain.get('from'), 86400);
  const all = asked({ days: 7, group: 'events', router: 'rtr_x', severity: 'warning', words: ' Radar ' }, '5:tmm_1');
  assert.equal(all.get('source'), 'ni_events,ni_incidents,tm_index,tm_refs');
  assert.deepEqual([all.get('router_id'), all.get('min_severity'), all.get('q'), all.get('cursor')], ['rtr_x', 'warning', 'Radar', '5:tmm_1']);
  assert.ok(all.get('match').split(',').includes('router_log.dfs.radar_detected'));
});

test('a word finds the code behind the text of the page, one list for every word', () => {
  const [wrong, router] = M.matchParam('falsches gateway').split(';').map(p => p.split(','));
  assert.ok(wrong.includes('router_log.wifi.psk_mismatch'));
  assert.ok(!wrong.includes('router_log.wifi.connected') && Array.isArray(router));
  assert.equal(M.matchParam('ab zz9'), '', 'too short or unknown: only the server searches');
  // what the server takes at most (log_query.MATCH_MAX and MATCH_CHARS)
  for (const word of ['wlan', 'der', 'router', 'konfiguration wlan router ein'].map(M.matchParam)) {
    assert.ok(word.split(/[,;]/).length <= 304 && word.length <= 12000, String(word.length));
  }
});

test('switched on and off share a key: the finished sentence decides', () => {
  const off = entry('changes', 'wifi', { log: { name: 'Gast', before: true, after: false } });
  assert.equal(M.entryTitle(off), 'WLAN „Gast“ ausgeschaltet');
  assert.ok(M.fits(off, 'WLAN aus') && !M.fits(off, 'eingeschaltet'));
  assert.ok(M.matchParam('eingeschaltet').includes('changes.wifi'));
});

test('a known code has a sentence, an unknown line its wording, and "Einfach" never a raw line', () => {
  const known = entry('router_log', 'wifi.psk_mismatch', { client_name: 'Tablet', log: { program: 'hostapd', count: 6, last: NOW / 1000 - 5, about_device: true } });
  assert.equal(M.entryTitle(known), 'Falsches WLAN-Passwort');
  assert.equal(M.entryNote(known, NOW), 'Gerät: Tablet');
  assert.match(M.repeatText(known), /^6-mal, zuletzt \d\d:\d\d$/);
  const raw = entry('router_log', 'message', { severity: 'warning', text: 'foo: strange [Gerät]', log: { program: 'foo' } });
  assert.equal(M.entryTitle(raw), 'foo: strange [Gerät]');
  assert.equal(M.plainTitle(raw), 'Der Router meldet einen Fehler');
  assert.doesNotMatch(html(M.HappenedBody, { entries: [raw], now: NOW }), /strange/);
});

test('fields are named, foreign ones left out, and nothing is run as HTML', () => {
  const e = entry('router_log', 'auth.ssh_failed', { severity: 'warning', log: { program: 'dropbear', received: true, estimated: true, fields: { user: 'other', ip: '203.0.113.9', from: 'local', odd: 'x' } } });
  const facts = Object.fromEntries(M.entryFacts(e));
  assert.deepEqual([facts['Benutzer'], facts['Adresse im Internet'], facts['Herkunft']], ['ein anderer Name', '203.0.113.9', 'aus deinem Netz']);
  assert.ok(!('odd' in facts) && /geschätzt/.test(facts['Zeit']) && /nicht bewiesen/.test(facts['Weg']));
  const row = html(M.LogRow, { e: entry('router_log', 'message', { text: '<img src=x onerror=1>' }), now: NOW });
  assert.ok(row.includes('&lt;img') && !row.includes('<img'));
});

test('an outage says how long; one that lasts says so', () => {
  const gone = entry('internet_log', 'wan', { severity: 'critical', params: { offline_s: 420 }, end: 1, end_state: 'closed', fleet: true, router_name: null });
  assert.equal(M.entryTitle(gone), 'Das Internet war weg');
  assert.equal(M.entryNote(gone, NOW), '7 Min. · Hauptrouter ohne Verbindung zum Anbieter');
  assert.equal(M.entryTitle({ ...gone, endState: 'open' }), 'Das Internet ist weg');
});

test('missing sources are named, a group with one readable source is not', () => {
  const s = (id, state) => ({ id, state });
  assert.equal(M.missingText([s('router_log', 'off'), s('security_timeline', 'unreadable'), s('tm_index', 'off'), s('ni_events', 'ok')]),
    'Router-Meldungen (ausgeschaltet), Sicherheit (gerade nicht lesbar)');
  assert.equal(M.missingText([s('changes', 'empty')]), '');
});

test('equal sentences of a day are one row in "Einfach", outages never', () => {
  const again = () => entry('router_log', 'message', { severity: 'warning', text: `x ${n}`, log: { count: 2 } });
  const outage = () => entry('internet_log', 'wan', { params: { offline_s: 60 } });
  const rows = M.foldPlain([again(), again(), outage(), outage()], NOW);
  assert.deepEqual(rows.map(r => r.count), [4, 1, 1]);
});

test('the two lists of "Einfach" end where the first of them was cut', async () => {
  const at = (ts, id) => ({ ...entry('changes', 'wifi'), ts, id });
  const page = (entries, nextCursor) => ({ entries, nextCursor, sources: [], routers: [], truncated: false, recording: true });
  const api = { page: async q => (q.sources[0] === 'router_log' ? page([at(90, 'r1'), at(50, 'r2')], '50000:tmm_1') : page([at(80, 'a'), at(40, 'b')], null)) };
  const both = await M.plainApi(api).page(question({}), NOW, 50);
  assert.deepEqual([both.entries.map(e => e.id), both.nextCursor], [['r1', 'a', 'r2'], '50000:tmm_1']);
});

test('an empty page with a cursor is not the end of the search', async () => {
  const page = (entries, nextCursor) => ({ entries, nextCursor, sources: [], routers: [], truncated: false, recording: true });
  const pages = { start: page([], '3'), 3: page([], '2'), 2: page([entry('changes', 'wifi')], '1') };
  const found = await M.firstHits(async c => pages[c ?? 'start']);
  assert.deepEqual([found.entries.length, found.nextCursor], [1, '1']);
  let asked = 0;
  await M.firstHits(async () => { asked += 1; return page([], '9'); }, null, 5);
  assert.equal(asked, 5, 'it gives up and says so');
});

test('the file has the shown sentence and one column per kind of information', () => {
  const [head, row] = M.entryTable([entry('router_log', 'system.boot', { log: { count: 2, program: 'kernel', fields: { channel: 36 } } })], NOW);
  const cells = Object.fromEntries(head.map((h, i) => [h, row[i]]));
  assert.deepEqual([cells['Meldung'], cells['Anzahl'], cells['Router'], cells['Einzelheiten']], ['Router neu gestartet', 2, 'Gateway', 'Kanal: 36']);
});

test('the settings: three switches, size, and nobody without rights gets the list', () => {
  const initial = M.parseSettings({ enabled: true, bytes: 1_840_000, oldest_day: '2026-10-04', receiving: true });
  const page = html(M.LogSettingsPanel, { api: {}, onChanged() {}, initial });
  assert.equal(page.match(/role="switch"/g).length, 3);
  assert.match(page, /1,8 MB von höchstens 50 MB, das Älteste ist vom 4\.10\.2026/);
  assert.match(page, /Port 5514/);
  const past = React.createElement('p', null, 'Zeitleiste');
  assert.equal(html(M.LogTab, { api: null, past, start: 'messages' }), '<p>Zeitleiste</p>');
});

test('the invented log answers like the server', async () => {
  const api = M.createMockLogApi();
  const first = await api.page(question({ days: 90 }), NOW, 50);
  assert.ok(first.entries.length === 12 && first.nextCursor);
  const found = await api.page(question({ days: 90, words: 'falsches passwort' }), NOW, 50);
  assert.deepEqual(found.entries.map(M.entryTitle), ['Falsches WLAN-Passwort', 'Wiederholt falsches Passwort am Router']);
});

test('the saved file runs nothing a stranger wrote into a log line', () => {
  const hostile = ['=HYPERLINK("http://x.example";"a")', '+1+cmd|\' /C calc\'!A0', '-2+3', '@SUM(A1)', '\t=1', ' =1'];
  const entries = hostile.map(text => entry('router_log', 'message', { text, router_name: text, log: { program: '-x', count: 2, fields: { iface: text } } }));
  const lines = M.csvText(M.entryTable(entries, NOW)).replace(/^\uFEFF/, '').split('\r\n').slice(1, -1);
  assert.equal(lines.length, hostile.length);
  for (const line of lines) {
    // split at the semicolons outside of quotes
    const cells = line.match(/("(?:[^"]|"")*"|[^;]*)(;|$)/g).map(c => c.replace(/;$/, '').replace(/^"/, ''));
    for (const cell of cells) assert.doesNotMatch(cell, /^\s*[=+\-@]|^[\t\r]/, cell);
  }
});
