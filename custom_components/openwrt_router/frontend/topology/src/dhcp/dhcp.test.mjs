// DHCP of all routers: wording, rules and all views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/dhcp-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './dhcpModel';",
        "export * from './dhcpMock';",
        "export { createDhcpApi } from './dhcpApi';",
        "export * from './DhcpCard';",
        "export * from './DhcpView';",
        "export * from './DhcpParts';",
        "export * from './FixedAddress';",
        "export { installDhcp } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = markup => markup.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const html = (view, props) => renderToStaticMarkup(React.createElement(M[view], props));
const state = (more = {}) => ({ ...structuredClone(M.MOCK_DHCP), ...more });
const card = (initial, admin = true) => html('DhcpCard', { api: M.createMockDhcpApi('default', 1, admin), initial });
const tab = (initial, admin = true) => html('DhcpTab', { api: M.createMockDhcpApi('default', 1, admin), initial });
/** What useDhcp gives, without its effects. */
const dhcp = (more = {}) => ({ state: state(), offline: false, busy: false, locked: false, asking: null, error: null, ...more });
const preview = (more = {}) => ({ router: 'e1', title: 'Router Flur', lines: [], warnings: [], confirm: false, locked: false, hash: 'x', ...more });

test('the card: names, a switch in every row, no router and no MAC', () => {
  const markup = card(state());
  const words = text(markup);
  assert.match(words, /Router Flur verteilt alle Adressen/);
  assert.match(words, /Drucker 192\.0\.2\.112 Bekommt immer diese Adresse/);
  assert.equal(M.deviceName(state().networks[0].devices[4]), 'Gerät von Beispiel GmbH');
  assert.match(words, /Heizung 192\.0\.2\.20 Adresse kommt nicht vom Router/);
  assert.match(markup, /aria-checked="true" aria-label="Drucker: immer dieselbe Adresse"/);
  assert.match(markup, /aria-checked="false" aria-label="Laptop Büro: immer dieselbe Adresse"/);
  assert.doesNotMatch(words, /00:11:22|Router Dachboden 192/);
  assert.match(words, /Alle 8 Geräte anzeigen/);
  assert.match(words, /Heimnetz.*Gäste-Netz/);
});

test('nothing for other users, nothing without routers', () => {
  assert.equal(card(state(), false), '');
  assert.equal(card(state({ routers: [] })), '');
  assert.match(text(tab(state(), false)), /nur Administratoren/);
});

test('locked, off and on say so', () => {
  assert.match(text(card(state({ released: false, enabled: false }))), /Noch gesperrt/);
  assert.match(text(card(state({ enabled: false }))), /Aus\. Du kannst alles nur ansehen/);
  assert.match(text(card(state())), /An\. Jede Änderung lässt sich zurücknehmen/);
});

test('the expert tab shows ranges, options and entries without a network', () => {
  const words = text(tab(state()));
  for (const part of [/192\.0\.2\.100 – 192\.0\.2\.249/, /12 Stunden/, /fd00:1::\/60, 3 Adressen vergeben/, /6 von 150 Adressen belegt/, /alter-server/, /00:11:22:00:00:02/, /Bekommt seine Adresse selbst von einem anderen/, /nicht änderbar: Router Keller/]) {
    assert.match(words, part);
  }
});

test('a finding has plain words and its button', () => {
  const two = { kind: 'two_servers', tone: 'bad', data: { routers: ['A', 'B'], sure: true }, fix: { kind: 'server', router: 'e2', interface: 'lan', on: false } };
  const s = state();
  s.networks[0].findings = [two];
  const words = text(card(s));
  assert.match(words, /Zwei Router verteilen Adressen/);
  assert.match(words, /Router Dachboden soll keine mehr verteilen/);
  assert.equal(M.headline(s).tone, 'bad');
  const taken = M.findingText({ kind: 'address_taken', tone: 'warn', data: { ip: '192.0.2.9', mac: 'a', other: 'b' }, fix: null }, s);
  assert.match(taken.title, /192\.0\.2\.9 ist ein anderes Gerät eingetragen/);
  assert.match(taken.advice, /neuer Netzwerkkarte.*veraltet/);
  assert.doesNotMatch(taken.advice, /[Tt]renne/);
  assert.match(M.findingText({ ...two, data: { ...two.data, sure: false } }, s).title, /Vielleicht/);
});

test('the question: lines, warnings, second yes, and no button while locked', () => {
  const asking = { at: 'x', change: {}, preview: preview({ lines: [['server', 'on', 'off']], warnings: [{ code: 'last_server' }], confirm: true }) };
  const markup = html('Ask', { at: 'x', dhcp: dhcp({ asking }) });
  assert.match(text(markup), /Vergibt keine Adressen mehr.*niemand mehr Adressen.*Ja, danach soll/);
  assert.match(markup, /disabled=""[^>]*>Jetzt ändern/);
  const plain = { at: 'x', change: {}, preview: preview({ lines: [['address', null, '192.0.2.9']] }) };
  assert.doesNotMatch(html('Ask', { at: 'x', dhcp: dhcp({ asking: plain }) }), /disabled=""/);
  assert.match(html('Ask', { at: 'x', dhcp: dhcp({ asking: plain, locked: true, state: state({ enabled: false }) }) }), /Änderungen erlauben.*disabled=""/s);
  const range = html('Ask', { at: 'x', dhcp: dhcp({ asking: { ...plain, preview: { ...plain.preview, locked: true } } }) });
  assert.match(range, /noch nicht freigegeben.*disabled=""[^>]*>Jetzt ändern/s);
  assert.equal(html('Ask', { at: 'y', dhcp: dhcp({ asking: plain }) }), '');
});

test('a run: steps, every end its own sentence, the way back', () => {
  const run = more => text(html('RunPanel', { dhcp: dhcp({ state: state({ run: M.mockRun(more) }) }) }));
  assert.match(run({ phase: 'verifying' }), /Router Flur wird umgestellt Tablet Küche: Bekommt immer 192\.0\.2\.117/);
  assert.match(run({ state: 'done', can_undo: true, asked_through: 'Router Dachboden' }), /Gespeichert.*Router Dachboden hat danach.*Rückgängig machen/);
  assert.doesNotMatch(run({ state: 'reverted', reason: 'no_address' }), /Rückgängig/);
  const ends = ['done', 'failed', 'reverted', 'unclear', 'interrupted'].map(s => M.runHead(M.mockRun({ state: s })).text);
  assert.equal(new Set(ends).size, 5);
});

test('lines and times in plain words', () => {
  assert.equal(M.lineText(['address', '192.0.2.4', '192.0.2.5']), 'Feste Adresse vorher 192.0.2.4, danach 192.0.2.5');
  assert.equal(M.lineText(['lease_time', '12h', '7d']), 'Gültigkeit einer Adresse: vorher 12 Stunden, danach 7 Tage');
  assert.equal(M.lineText(['dns', null, '9.9.9.9']), 'DNS-Server: vorher der Router selbst, danach 9.9.9.9');
  assert.equal(M.lineText(['name', null, 'drucker']), 'Name im Netz: drucker');
  assert.deepEqual(['90', '30m', '1h', '1d', 'infinite', 'x'].map(M.leaseText), ['90 Sekunden', '30 Minuten', '1 Stunde', '1 Tag', 'unbegrenzt', 'x']);
});

test('the form sends only what was changed', () => {
  const net = M.MOCK_DHCP.networks[0].routers[0];
  const form = M.poolForm(net);
  assert.equal(M.poolChange(net, { ...form, first: ' 192.0.2.100 ' }), null);
  assert.deepEqual(M.poolChange(net, { ...form, dns: '9.9.9.9, 1.1.1.1', options: '42,192.0.2.7\n\n' }), {
    kind: 'pool', router: 'e1', interface: 'lan', dns: ['9.9.9.9', '1.1.1.1'], options: ['42,192.0.2.7'],
  });
  assert.deepEqual(M.poolChange(net, { ...form, last: '192.0.2.200' }), { kind: 'pool', router: 'e1', interface: 'lan', first: '192.0.2.100', last: '192.0.2.200' });
});

test('every code of the backend has a text', () => {
  const read = name => readFileSync(join(here, `../../../../${name}.py`), 'utf8');
  const [engine, model, shell] = ['dhcp_engine', 'dhcp_model', 'dhcp_shell'].map(read);
  const all = (source, pattern) => [...source.matchAll(pattern)].map(m => m[1]);
  const later = M.reasonText('no such code');
  const reasons = new Set([
    ...all(engine, /(?:_StopRun|DhcpError)\("(\w+)"\)/g), ...all(engine, /run\.reason = "(\w+)"/g),
    ...all(model, /ChangeRefused\("(\w+)"\)/g), ...all(model, /_text\([^)]*"(bad_\w+)"\)/g), ...all(shell, /fail ([a-z_]+)/g),
  ]);
  assert.ok(reasons.size > 35, String(reasons.size));
  const internal = ['internal', 'not_applied', 'not_healthy', 'not_root'];
  for (const code of reasons) if (!internal.includes(code)) assert.notEqual(M.reasonText(code), later, code);
  const warnings = new Set(all(model, /"code": "(\w+)"/g));
  assert.equal(warnings.size, 8);
  for (const code of warnings) assert.notEqual(M.warningText({ code, count: 2 }), M.warningText({ code: 'x' }), code);
  const findings = new Set(all(model, /Finding\(\s*"(\w+)"/g));
  ['foreign_server', 'served_elsewhere', 'full', 'nearly_full'].forEach(k => findings.add(k));
  assert.equal(findings.size, 12);
  const s = state();
  for (const kind of findings) {
    const f = { kind, tone: 'warn', fix: null, data: { routers: ['A', 'B'], macs: [], ip: '192.0.2.9' } };
    assert.notEqual(M.findingText(f, s).title, M.findingText({ ...f, kind: 'x' }, s).title, kind);
  }
});

test('the client: a read, and changes in the body', async () => {
  const calls = [];
  const hass = { user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return M.MOCK_DHCP; } };
  const api = M.createDhcpApi(() => hass);
  await api.load();
  await api.load(true);
  await api.change({ kind: 'reserve', mac: 'x' }, 'h', false);
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [['GET', 'openwrt_router/dhcp'], ['GET', 'openwrt_router/dhcp?refresh=1'], ['POST', 'openwrt_router/dhcp/change']]);
  assert.deepEqual(calls[2][2], { change: { kind: 'reserve', mac: 'x' }, hash: 'h', confirmed: false });
});

test('the tab is there for administrators once it is installed; the switch needs the panel', () => {
  const shown = () => M.getEnterpriseTabs().some(t => t.id === 'dhcp');
  M.installDhcp(M.createMockDhcpApi('default', 1, false));
  assert.equal(shown(), false);
  M.installDhcp(M.createMockDhcpApi());
  assert.equal(shown(), true);
  assert.equal(html('FixedAddress', { mac: '00:11:22:00:00:02' }), '');
});

test('a device in two networks counts where it has its address', () => {
  const s = state();
  s.networks[1].devices.push({ ...s.networks[0].devices[1], kind: 'self', reserved: null });
  s.networks.reverse();
  assert.equal(M.homeOf(s, '00:11:22:00:00:02').network.interface, 'lan');
  assert.equal(M.homeOf(s, '00:11:22:00:00:FF'), null);
});
