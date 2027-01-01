// Internet log: words, files and the card in both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/internetlog-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './ilLogic';",
        "export * from './InternetLogCard';",
        "export { createInternetLogApi } from '../api';",
        "export { SimpleView } from '../simple/SimpleView';",
        "export { AlertsView } from '../components/AlertsView';",
        "export { MOCK_DATA } from '../mockData';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const TZ = 'Europe/Berlin';
const T0 = 1_798_365_600; // 2026-12-27 11:00 in Berlin
const outage = (extra = {}) => ({
  start: T0, end: T0 + 600, offline_s: 600, cause: 'wan', ongoing: false, start_unknown: false, end_unknown: false, ...extra,
});
const report = (extra = {}) => ({
  recording_since: T0 - 86_400, from: T0 - 86_400, until: T0 + 86_400, now: 'online', online_s: 172_200, offline_s: 600,
  router_s: 0, unmeasured_s: 0, availability_pct: 99.65, outage_count: 1, longest_s: 600, outages: [outage()], others: [], ...extra,
});
const none = { online_s: 0, offline_s: 0, outage_count: 0, longest_s: 0, outages: [], availability_pct: null };
const card = (r, expert = false, days = 30) =>
  renderToStaticMarkup(React.createElement(M.InternetLogBody, { report: r, days, expert }));

test('durations read like speech and are exact in the file', () => {
  assert.deepEqual([0, 59, 60, 725, 3600, 11_100, 90_000, 200_000].map(M.durationText),
    ['unter 1 Min.', 'unter 1 Min.', '1 Min.', '12 Min.', '1 Std.', '3 Std. 5 Min.', '1 Tag 1 Std.', '2 Tage 7 Std.']);
  assert.deepEqual([0, 61, 3661, 360_000].map(M.durationExact), ['0:00:00', '0:01:01', '1:01:01', '100:00:00']);
});

test('no measurement is never called "no outage"', () => {
  assert.equal(M.summaryText(report(none)), 'Es gibt noch keine Messung.');
  assert.equal(M.summaryText(report({ ...none, online_s: 60 })), 'Kein Ausfall gemessen.');
  assert.match(M.summaryText(report()), /einmal weg, zusammen 10 Min\.$/);
  assert.match(M.reportHtml(report(none), TZ), /noch keine Messung/);
});

test('time that is not counted is named', () => {
  assert.equal(M.notCountedText(report()), null);
  assert.match(M.notCountedText(report({ unmeasured_s: 7200, router_s: 180 })),
    /^2 Std\. nicht gemessen, 3 Min\. Hauptrouter nicht erreichbar\. Diese Zeit zählt weder als Ausfall noch/);
});

test('a period that begins before the recording says so', () => {
  const r = report();
  assert.equal(M.startsLater(r, 30, T0 * 1000), true);
  assert.equal(M.startsLater(r, 1, T0 * 1000), false);
  assert.match(card(r), /Aufgezeichnet wird erst seit/);
});

test('unknown limits and a running outage', () => {
  assert.equal(M.outageWhen(outage(), TZ), '27.12.2026, 11:00 bis 11:10');
  assert.equal(M.rangeText(T0, T0 + 86_400, TZ), '27.12.2026, 11:00 bis 28.12.2026, 11:00');
  assert.match(M.outageWhen(outage({ end: null, ongoing: true }), TZ), /dauert an$/);
  const o = outage({ start_unknown: true, end_unknown: true });
  assert.match(M.outageWhen(o, TZ), /^spätestens ab .* bis mindestens /);
  assert.equal(M.outageLength(o), 'mind. 10 Min.');
});

test('CSV: one table, German Excel, uncounted time in rows of its own', () => {
  const r = report({
    unmeasured_s: 300, router_s: 60, outages: [outage({ end_unknown: true })],
    others: [
      { start: T0 + 600, end: T0 + 900, state: 'unmeasured', code: 'ha_off' },
      { start: T0 - 90_000, end: T0 - 86_340, state: 'router', code: 'restart' },
    ],
  });
  const csv = M.reportCsv(r, TZ);
  assert.ok(csv.startsWith('\uFEFFInternet-Protokoll\r\n'));
  const lines = csv.trimEnd().split('\r\n');
  const at = lines.findIndex(l => l.startsWith('Art;Beginn;'));
  assert.equal(lines.length - at - 1, 3);
  // in order of time, clipped to the period
  assert.match(lines[at + 1], /^Router nicht erreichbar;26\.12\.2026, 11:00:00;26\.12\.2026, 11:01:00;0:01:00;60;/);
  assert.match(lines[at + 2], /^Internet weg;27\.12\.2026, 11:00:00;27\.12\.2026, 11:10:00;0:10:00;600;"Hauptrouter ohne .*; Ende unbekannt/);
  assert.match(lines[at + 3], /^Nicht gemessen;.*;0:05:00;300;Home Assistant lief nicht/);
  assert.ok(csv.includes('Nicht gemessen;0:05:00'));
  assert.ok(csv.includes('Zeitzone;Europe/Berlin'));
});

test('an outage with unmeasured parts explains its shorter duration', () => {
  assert.match(M.reportCsv(report({ outages: [outage({ end: T0 + 5000 })] }), TZ), /Dauer ohne nicht gemessene Zeit/);
  assert.match(M.reportCsv(report({ from: T0 + 60 }), TZ), /Dauer nur innerhalb des Zeitraums/);
});

test('HTML file: complete, without scripts or anything from a server', () => {
  const html = M.reportHtml(report({ others: [{ start: T0 + 700, end: T0 + 800, state: 'unmeasured', code: '<b>' }] }), TZ);
  assert.ok(html.startsWith('<!doctype html>') && html.includes('charset="utf-8"'));
  assert.doesNotMatch(html, /<script|src=|href=|url\(|<b>/);
  assert.match(html, /Nicht gezählte Zeiten/);
  assert.match(html, /So wurde gemessen/);
  assert.equal(M.fileName(report(), TZ, 'html'), 'internet-protokoll_2026-12-26_2026-12-28.html');
});

test('the card: simple has one file, expert has the numbers', () => {
  const r = report({ outages: Array.from({ length: 7 }, (_, i) => outage({ start: T0 + i * 3600, end: T0 + i * 3600 + 60 })), outage_count: 7,
    others: [{ start: T0, end: T0 + 60, state: 'unmeasured', code: 'gap' }] });
  const simple = card(r);
  assert.match(simple, /Datei für den Anbieter speichern/);
  assert.doesNotMatch(simple, /CSV|99,65|Nicht gezählte/);
  assert.equal(simple.match(/<li>/g).length, 5);
  assert.match(simple, /Alle 7 Ausfälle anzeigen/);
  const expert = card(r, true);
  assert.match(expert, /Als Tabelle \(CSV\)/);
  assert.match(expert, /99,65\s%/);
  assert.match(expert, /Nicht gezählte Zeiten \(1\)/);
  // nothing recorded: no empty file
  assert.doesNotMatch(card(report({ ...none, from: T0, until: T0 })), /speichern/);
});

test('both views show it, and only with a source', () => {
  const load = () => new Promise(() => {});
  const props = { data: M.MOCK_DATA, onViewChange() {}, onOpenExpert() {} };
  const simple = p => renderToStaticMarkup(React.createElement(M.SimpleView, { ...props, ...p }));
  assert.match(simple({ internetLog: load }), /Internet-Protokoll/);
  assert.doesNotMatch(simple({}), /Internet-Protokoll/);
  const quiet = { ...M.MOCK_DATA, accessPoints: [], clients: [], gateway: { ...M.MOCK_DATA.gateway, status: 'online', pingMs: 5, wanConnected: true } };
  for (const data of [M.MOCK_DATA, quiet]) {
    const html = renderToStaticMarkup(React.createElement(M.AlertsView, { data },
      React.createElement(M.InternetLogCard, { load, refreshKey: data.timestamp, expert: true })));
    assert.match(html, /Internet-Protokoll/);
  }
});

test('the request', async () => {
  const calls = [];
  const load = M.createInternetLogApi(() => ({ callApi: async (...a) => { calls.push(a); return report(); } }));
  await load(90);
  assert.deepEqual(calls, [['GET', 'openwrt_topology/internet_log?days=90']]);
  await assert.rejects(M.createInternetLogApi(() => null)(7));
});

test('a request without an answer is given up, a late answer changes nothing, the next one works', async () => {
  let answer = () => new Promise(() => {});
  let asked = 0;
  const load = M.createInternetLogApi(() => ({ callApi: () => { asked += 1; return answer(); } }), 40);
  await assert.rejects(load(30), err => err.status === 408 && err.code === 'timeout');
  // just in time counts, after the limit it does not
  const after = ms => () => new Promise(resolve => setTimeout(() => resolve(report()), ms));
  answer = after(5);
  assert.deepEqual(await load(30), report());
  answer = after(150);
  await assert.rejects(load(30), err => err.status === 408);
  await new Promise(resolve => setTimeout(resolve, 200));
  answer = async () => report();
  assert.deepEqual(await load(30), report());
  assert.equal(asked, 4, 'one request per call, none repeated by itself');
  // an answer of Home Assistant with a status keeps its status
  answer = () => Promise.reject({ status_code: 403, body: {} });
  await assert.rejects(load(30), err => err.status === 403);
});

test('response time: a word for everybody, a row per day for experts, nothing invented', () => {
  const days = [{ day: '2026-12-02', avg_ms: 20, min_ms: 10, max_ms: 30, tests: 1000, missed: 5 }, { day: '2026-12-03', avg_ms: null, min_ms: null, max_ms: null, tests: 2, missed: 2 }];
  assert.equal(M.responseSummary({ avg_ms: 20, tests: 1002, missed: 7, days }), 'Antwortzeit im Schnitt 20 ms (schnell). Ohne Antwort: 0,7 % der Prüfungen.');
  assert.equal(M.responseSummary(undefined), null);
  assert.equal(M.responseSummary({ avg_ms: null, tests: 0, missed: 0, days: [] }), null);
  assert.equal(M.missedText({ tests: 5000, missed: 1 }), 'unter 0,1 %');
  assert.deepEqual(M.responseRow(days[1]), { day: '03.12.2026', avg: '—', range: '—', missed: '100 %' });
});
