// Sorting and CSV of the lists in "Experte" (utils/listSort, csv, listExport; components/ListTools).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');
const outFile = join(SRC, '../node_modules/.cache/list-tools-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: ["export * from './utils/listSort';", "export * from './utils/csv';", "export * from './utils/listExport';",
        "export { ListTools } from './components/ListTools';", "export { collectProblems } from './useAlerts';"].join('\n'),
      resolveDir: SRC, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

test('numbers and addresses sort by value, unknown stays last both ways', () => {
  const rows = ['192.168.1.10', '', '192.168.1.9', undefined, '192.168.1.100'];
  assert.deepEqual(M.sortRows(rows, r => r, false), ['192.168.1.9', '192.168.1.10', '192.168.1.100', '', undefined]);
  assert.deepEqual(M.sortRows(rows, r => r, true), ['192.168.1.100', '192.168.1.10', '192.168.1.9', '', undefined]);
  assert.deepEqual(M.sortRows([-60, undefined, -81, NaN, 0], r => r, false).slice(0, 3), [-81, -60, 0]);
  assert.equal(rows[0], '192.168.1.10', 'the given list stays as it was');
});

test('equal rows keep their order in both directions, case does not matter', () => {
  const rows = [{ n: 'b', i: 1 }, { n: 'a', i: 2 }, { n: 'B', i: 3 }];
  assert.deepEqual(M.sortRows(rows, r => r.n, false).map(r => r.i), [2, 1, 3]);
  assert.deepEqual(M.sortRows(rows, r => r.n, true).map(r => r.i), [1, 3, 2]);
});

test('a column title starts with its own direction and then turns', () => {
  assert.equal(M.nextHeadSort('score', '-reconnects'), '-reconnects');
  assert.equal(M.nextHeadSort('-reconnects', '-reconnects'), 'reconnects');
  assert.equal(M.nextHeadSort('reconnects', '-reconnects'), '-reconnects');
  assert.equal(M.nextHeadSort('name', 'name'), '-name');
});

test('every direction a column title can set is in the select and known to the backend', () => {
  const view = readFileSync(join(SRC, 'components/StabilityView.tsx'), 'utf8');
  const ids = [...view.matchAll(/\{ id: '(-?[a-z_0-9]+)', label/g)].map(m => m[1]);
  const heads = [...view.matchAll(/first: '(-?[a-z_]+)'/g)].map(m => m[1]);
  assert.equal(heads.length, 8);
  for (const h of heads) for (const id of [h, M.nextHeadSort(h, h)]) assert.ok(ids.includes(id), id);
  const py = readFileSync(join(SRC, '../../../client_views.py'), 'utf8');
  const known = [...py.slice(py.indexOf('_SORTS:'), py.indexOf('_WEEK_SORTS')).matchAll(/^ {4}"([a-z_0-9]+)":/gm)].map(m => m[1]);
  for (const id of ids) assert.ok(known.includes(id.replace(/^-/, '')), id);
});

test('CSV: quoting, formulas disarmed, numbers stay numbers', () => {
  const text = M.csvText([['a;b', 'say "hi"', 'x\ny', -67, null], ['=1+1', '@SUM(A1)', '-cmd', ' =2', '+49', '\t=3', 'nas-1']]);
  assert.equal(text, `\uFEFF"a;b";"say ""hi""";"x\ny";-67;\r\n'=1+1;'@SUM(A1);'-cmd;' =2;'+49;'\t=3;nas-1\r\n`);
});

const client = over => ({ id: 'c1', name: 'tablet', hostname: 'tab', ip: '192.0.2.10', mac: '02:00:00:00:00:01', apId: 'ap1', category: 'other', signal: -60, band: '5 GHz', status: 'online', ...over });
const gateway = { id: 'gw', name: 'gateway', model: 'M', ip: '192.0.2.1', wanIp: '', uptime: '1d', status: 'online' };
const ap = { id: 'ap1', name: 'ap1', model: 'M', ip: '192.0.2.2', uplinkType: 'wired', uplinkTo: 'gw', clientCount: 1, backhaulSignal: -60, status: 'online' };

test('CSV: no address turns into a number, no version into a date', () => {
  assert.equal(M.csvText([['192.168.178.120', '192.168.178.20', '24.10.4', 'OpenWrt 24.10.4']]), "\uFEFF'192.168.178.120;192.168.178.20;'24.10.4;OpenWrt 24.10.4\r\n");
});

test('devices without a chosen order: wired, then mesh, offline last', () => {
  const list = [['z', 'mesh'], ['b', 'wired'], ['off', 'wired', 'offline'], ['a', 'wired'], ['c', 'repeater']].map(([name, uplinkType, status = 'online']) => ({ name, uplinkType, status }));
  assert.deepEqual(M.byUplink(list).map(x => x.name), ['a', 'b', 'c', 'z', 'off']);
});

test('old data of a silent router is named and carries no measurements', () => {
  const [head, row, fresh] = M.clientTable([client({ stale: true, connectedSince: 99 }), client({ connectedSince: 99 })], () => 'ap1');
  const at = (r, h) => r[head.indexOf(h)];
  assert.deepEqual(['Signal (dBm)', 'Verbunden seit (Sekunden)', 'Datenstand'].map(h => at(row, h)), [undefined, undefined, 'veraltet']);
  assert.deepEqual(['Signal (dBm)', 'Verbunden seit (Sekunden)', 'Datenstand'].map(h => at(fresh, h)), [-60, 99, 'aktuell']);
  const [dh, off] = M.deviceTable([{ ap: { ...ap, status: 'offline', uptime: '3d' }, clients: 0 }]);
  assert.equal(off[dh.indexOf('Betriebszeit')], undefined);
});

test('clients: no placeholder signal, no owner or note', () => {
  const [head, row] = M.clientTable([client({ signalKnown: false, record: { owner: 'Someone', note: 'secret' } })], () => 'ap1');
  assert.equal(row.length, head.length);
  assert.equal(row[head.indexOf('Signal (dBm)')], undefined);
  assert.ok(!JSON.stringify(row).match(/Someone|secret/));
});

test('devices: a cable has no signal; every row fills the columns', () => {
  const [head, ...rows] = M.deviceTable([{ gateway, clients: 2 }, { ap, clients: 1 }]);
  assert.ok(rows.every(r => r.length === head.length));
  assert.equal(rows[1][head.indexOf('Signal der Anbindung (dBm)')], undefined);
});

test('alerts: one row for each row of the tab', () => {
  const data = { gateway, accessPoints: [{ ...ap, status: 'offline' }], clients: [client({ status: 'warning', signal: -78 }), client({ id: 'c2', status: 'offline' })] };
  const p = M.collectProblems(data);
  const rows = M.alertTable(p, data).slice(1);
  assert.equal(rows.length, p.total + p.hints.length + p.hintClients.length);
  assert.ok(rows.length >= 3 && rows.every(r => r.length === 4 && r[1] && r[3]));
});

test('the direction button only shows for a chosen order', () => {
  const html = key => renderToStaticMarkup(React.createElement(M.ListTools, { options: [{ key: '', label: 'x' }, { key: 'name', label: 'n' }], sort: { key, desc: false }, onSort() {}, onCsv() {} }));
  assert.ok(!html('').includes('↑'));
  assert.ok(html('name').includes('Aufsteigend sortiert'));
});
