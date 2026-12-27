// Weekly report: wording, gaps and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/weekly-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './weeklyModel';",
        "export * from './weeklyMock';",
        "export { createWeeklyApi } from './weeklyApi';",
        "export { WeeklyCard } from './WeeklyCard';",
        "export { WeeklyReportView } from './WeeklyReportView';",
        "export { installWeekly } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
        "export { typeLabel } from '../utils/intel';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const render = (view, data, admin = true) =>
  text(renderToStaticMarkup(React.createElement(M[view], { api: M.createMockWeeklyApi(admin), initial: data })));
const only = report => ({ ...M.MOCK_WEEKLY, reports: [report] });

test('a quiet week is only called quiet when it was watched completely', () => {
  assert.equal(M.weeklyHeadline(M.QUIET_WEEK).tone, 'ok');
  for (const coverage of [{ ratio: 0.5, incidents: 0.5 }, { ratio: 1, incidents: 0.5 }]) {
    const head = M.weeklyHeadline({ ...M.QUIET_WEEK, coverage });
    assert.equal(head.tone, 'unknown');
    assert.match(head.title, /Lücken/);
  }
  const blind = { ...M.QUIET_WEEK, routers: [M.QUIET_WEEK.routers[0], { ...M.QUIET_WEEK.routers[1], ratio: 0 }] };
  assert.equal(M.weeklyHeadline(blind).tone, 'unknown');
  assert.match(M.gapNotes(blind, null).join(' '), /AP Test \(0 % der Zeit\)/);
  assert.equal(M.weeklyHeadline({ ...M.QUIET_WEEK, incidents: null }).tone, 'unknown');
  assert.deepEqual(M.gapNotes(M.QUIET_WEEK, 'Europe/Berlin'), []);
});

test('gaps are named by day, also next to problems', () => {
  const head = M.weeklyHeadline(M.BUSY_WEEK);
  assert.equal(head.tone, 'bad');
  assert.match(head.title, /^3 Probleme/);
  assert.match(head.sub, /Lücken/);
  assert.match(M.gapNotes(M.BUSY_WEEK, null)[0], /Mi\., 16\.12\.; Do\., 17\.12\. teilweise/);
});

test('late start of the recording is said', () => {
  const r = { ...M.QUIET_WEEK, recorded_from: Date.UTC(2026, 11, 10, 11) / 1000 };
  assert.match(M.gapNotes(r, 'Europe/Berlin')[0], /begann erst am Do\., 10\.12\., 12:00 Uhr/);
  assert.match(M.timeLabel(r.recorded_from, 'No/Zone'), /10\.12\./);
});

test('days before the recording began are not blamed on Home Assistant', () => {
  const at = (d, h) => Date.UTC(2026, 11, d, h - 1) / 1000; // Europe/Berlin, winter
  const ratios = [0, 0, 0, 0, 0, 0, 0.02];
  const days = ratios.map((ratio, i) => ({ ...M.QUIET_WEEK.days[i], date: `2026-12-${21 + i}`, ratio }));
  const r = { ...M.QUIET_WEEK, start: '2026-12-21', end: '2026-12-27', final: false, days,
    recorded_from: at(27, 14), generated_at: at(27, 14) + 900 };
  const missing = report => M.gapNotes(report, 'Europe/Berlin').filter(n => n.includes('Es fehlen Daten'));
  assert.deepEqual(missing(r), []);
  assert.match(M.weeklyHeadline({ ...r, coverage: { ratio: 0.003, incidents: 0.003 } }).title, /Lücken/);
  // half a day possible on the first day: watched completely, and with a real gap
  const later = ratio => ({ ...r, final: true, recorded_from: at(23, 12), generated_at: at(28, 0) + 60,
    days: days.map((d, i) => ({ ...d, ratio: i < 2 ? 0 : i === 2 ? ratio : i === 6 ? 0 : 1 })) });
  assert.deepEqual(missing(later(0.5)), ['Es fehlen Daten: So., 27.12. Home Assistant lief da nicht oder kannte noch keinen Router.']);
  assert.match(missing(later(0.3))[0], /Daten: Mi\., 23\.12\. teilweise; So\., 27\.12\. Home/);
});

test('a restart has no duration', () => {
  const group = { type: 'system_reboot', severity: 'warning', count: 1, duration_s: 1860, open: 0, routers: ['AP Test'] };
  assert.equal(M.groupDetail(group, true), '1-mal · AP Test');
  assert.equal(M.groupDetail({ ...group, type: 'wan_down' }, true), '31 Minuten · AP Test');
});

test('download is compared only between two completely measured weeks', () => {
  const [gw] = M.QUIET_WEEK.routers;
  const next = { ...M.QUIET_WEEK, start: '2026-12-14', end: '2026-12-20', routers: [{ ...gw, rx: gw.rx * 1.5 }] };
  const weeks = [next, M.QUIET_WEEK];
  assert.equal(M.downloadChange(next, next.routers[0], weeks), 50);
  assert.equal(M.changeText(50), '50 % mehr Download als in der Woche davor');
  assert.equal(M.changeText(-2), 'etwa so viel wie in der Woche davor');
  assert.equal(M.downloadChange(M.BUSY_WEEK, M.BUSY_WEEK.routers[0], M.MOCK_WEEKLY.reports), null);
  assert.equal(M.downloadChange({ ...next, final: false }, next.routers[0], weeks), null);
  assert.equal(M.downloadChange(next, next.routers[0], [next]), null);
});

test('durations and percent in plain words', () => {
  assert.deepEqual([20, 60, 720, 3600, 3900, 97200].map(M.plainDuration),
    ['unter 1 Minute', '1 Minute', '12 Minuten', '1 Std.', '1 Std. 5 Min.', '1 Tag 3 Std.']);
  assert.equal(M.percent(0.9996), '99 %');
  assert.equal(M.percent(1), '100 %');
});

test('every incident type of the panel has a label, unknown ones do not break', () => {
  const src = readFileSync(join(here, '../utils/intel.ts'), 'utf8').split('const RECOMMENDATION')[0];
  const types = [...src.matchAll(/^ {2}([a-z_]+): '/gm)].map(m => m[1]);
  assert.ok(types.length > 25);
  const jargon = /\b(WAN|DHCP|LLDP|Uplink|CPU|AP|Client)\b/;
  for (const t of types.filter(x => !['wan_ip_changed', 'lan_lldp_change'].includes(x))) {
    assert.doesNotMatch(M.plainTitle(t), jargon, t);
  }
  assert.equal(M.plainTitle('brand_new'), M.typeLabel('brand_new'));
});

test('"Einfach": last finished week, plain words, no address', () => {
  const html = render('WeeklyCard', M.MOCK_WEEKLY);
  for (const s of ['3 Probleme', 'Das Internet war weg', '2-mal, zusammen 1 Std.', '3 neue Geräte', 'tablet-test',
    'Gerät ohne Namen', '162,4 GB geladen', 'Höchstens 27', 'Es fehlen Daten']) assert.ok(html.includes(s), s);
  assert.doesNotMatch(html, /WAN|MAC|00:5E|wan_down/);
});

test('without data nothing is called fine', () => {
  const empty = {
    ...M.QUIET_WEEK, coverage: { ratio: 0, incidents: 0 }, days: M.QUIET_WEEK.days.map(d => ({ ...d, ratio: 0, rx: null, tx: null, peak: null })),
    routers: M.QUIET_WEEK.routers.map(r => ({ ...r, ratio: 0, up_s: 0, wan_s: 0, rx: null, tx: null })), devices_peak: null, incidents: null,
  };
  const simple = render('WeeklyCard', only(empty));
  assert.match(simple, /keine Daten/);
  assert.match(simple, /Nicht gemessen/);
  assert.doesNotMatch(simple, /ruhig/);
  const expert = render('WeeklyReportView', only(empty));
  assert.match(expert, /Problemsuche lief nicht/);
  assert.match(expert, /unbekannt/);
  assert.doesNotMatch(expert, /ruhig|100 %|Keine Vorfälle/);
});

test('"Experte": figures, tables and addresses', () => {
  const html = render('WeeklyReportView', M.MOCK_WEEKLY);
  for (const s of ['78 %', 'kritisch 2, Warnung 1, Hinweis 1', 'Internet ausgefallen', '00:00:5E:00:53:02', 'privat, kann wechseln',
    'WAN Router Test', 'Mindestwerte']) assert.ok(html.includes(s), s);
});

test('only administrators see the switch, and it starts off', () => {
  for (const view of ['WeeklyCard', 'WeeklyReportView']) {
    assert.match(render(view, M.MOCK_WEEKLY), /Montags ab 8 Uhr/);
    assert.doesNotMatch(render(view, M.MOCK_WEEKLY, false), /Montags ab 8 Uhr/);
  }
  const html = renderToStaticMarkup(React.createElement(M.WeeklyCard, { api: M.createMockWeeklyApi(true), initial: M.MOCK_WEEKLY }));
  assert.doesNotMatch(html, /checked/);
});

test('the Enterprise tab appears with its client and does not come first', () => {
  assert.ok(!M.getEnterpriseTabs().some(t => t.id === 'weekly'));
  M.installWeekly(M.createMockWeeklyApi(true));
  const tab = M.getEnterpriseTabs().find(t => t.id === 'weekly');
  assert.equal(tab.title, 'Wochenbericht');
  assert.equal(tab.order, 65);
});

test('client: paths, method and body', async () => {
  const calls = [];
  const api = M.createWeeklyApi(() => ({
    callApi: async (...args) => { calls.push(args); return { notify: true }; }, user: { is_admin: true },
  }));
  await api.load();
  await api.setNotify(true);
  assert.deepEqual(calls, [
    ['GET', 'openwrt_router/weekly', undefined],
    ['POST', 'openwrt_router/weekly/settings', { notify: true }],
  ]);
  assert.equal(api.isAdmin(), true);
});

test('internet log: measured availability, and its gaps are gaps too', () => {
  const internet = { ratio: 0.6, offline_s: 60, availability_pct: 99.98, recorded_from: null };
  const r = { ...M.QUIET_WEEK, internet };
  assert.equal(M.weeklyHeadline(r).tone, 'unknown');
  assert.match(M.gapNotes(r, null).join(' '), /Internet wurde nur in 60 %/);
  assert.match(render('WeeklyReportView', only(r)), /Internet verfügbar 99,98 % gemessen in 60 %/);
});
