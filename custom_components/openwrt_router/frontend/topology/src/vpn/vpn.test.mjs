// VPN status: wording and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/vpn-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './vpnModel';",
        "export * from './vpnMock';",
        "export { createVpnApi } from './vpnApi';",
        "export { VpnCard } from './VpnCard';",
        "export { VpnView } from './VpnView';",
        "export { DeviceAccess } from './VpnDevices';",
        "export { TopologyFetchError } from '../api';",
        "export { installVpn } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const render = (view, scenario, admin = true) => text(renderToStaticMarkup(React.createElement(M[view], {
  api: M.createMockVpnApi(scenario, admin), initial: M.mockVpn(scenario, admin),
})));

test('"Einfach": the VPN stands and who is connected', () => {
  const html = render('VpnCard', 'usual', false);
  assert.match(html, /Das VPN steht, 2 Verbindungen/);
  assert.match(html, /Verbunden: Handy Beispiel, Ferienhaus/);
  assert.doesNotMatch(html, /Laptop|51820|198\.51|Handshake/);
});

test('"Einfach": nobody connected is normal, not a problem', () => {
  const html = render('VpnCard', 'idle');
  assert.match(html, /bereit, gerade ist niemand verbunden/);
  assert.match(html, /Das ist normal/);
});

test('"Einfach": down, unknown and missing are told apart', () => {
  assert.match(render('VpnCard', 'down'), /! Das VPN läuft nicht/);
  assert.match(render('VpnCard', 'unreachable'), /\? Unbekannt, ob das VPN läuft/);
  for (const s of ['missing', 'denied']) assert.match(render('VpnCard', s), /\? Das VPN ist eingeschaltet Wer verbunden ist, ist nicht bekannt/);
});

test('switched off on purpose is no fault', () => {
  const html = render('VpnCard', 'off');
  assert.match(html, /\? Das VPN ist ausgeschaltet/);
  assert.match(html, /\? DuckDNS ist ausgeschaltet/);
  assert.match(html, /Einschalten/);
  assert.doesNotMatch(html, /läuft nicht/);
  assert.match(render('VpnView', 'down'), /Tunnel gestört: Er sollte laufen/);
});

test('DuckDNS: a card of its own, also without a VPN; the reason in plain words', () => {
  assert.match(render('VpnCard', 'ddns'), /✓ DuckDNS läuft/);
  const html = render('VpnCard', 'ddnsproblem');
  assert.match(html, /! DuckDNS ist gestört Betroffen: duckdns_garten Seit dem Start des Routers hat der Anbieter keine Adresse angenommen/);
  assert.doesNotMatch(html, /VPN steht/);
  assert.match(M.ddnsHead({ name: 'DynDNS', state: null, reason: null, entries: [] }).title, /^Unbekannt/);
  assert.equal(M.ddnsReason('new code'), 'Der Router nennt keinen Grund.');
  const view = render('VpnView', 'ddns');
  for (const s of ['DuckDNS auf Hauptrouter', 'duckdns_haus', 'vor 1 Std.', 'beispiel1.example.org', '198.51.100.99']) assert.ok(view.includes(s), s);
});

test('buttons, names and addresses are for administrators only', () => {
  for (const view of ['VpnCard', 'VpnView']) {
    assert.match(render(view, 'ddns'), /Ausschalten/);
    assert.doesNotMatch(render(view, 'ddns', false), /Ausschalten(?! gilt)|usschalten<|example\.org|198\.51/);
  }
  assert.doesNotMatch(render('VpnCard', 'unreachable'), /Ausschalten|Einschalten/);
});

test('one VPN access or one DuckDNS entry of several has a button of its own', () => {
  for (const view of ['VpnCard', 'VpnView']) {
    const html = renderToStaticMarkup(React.createElement(M[view], { api: M.createMockVpnApi('ddnsone', true), initial: M.mockVpn('ddnsone') }));
    for (const label of ['VPN-Zugang Ferienhaus ausschalten', 'VPN-Zugang Laptop einschalten', 'DuckDNS duckdns_haus ausschalten', 'DuckDNS duckdns_garten einschalten']) {
      assert.ok(html.includes(`aria-label="${label}"`), label);
    }
    assert.match(html, />Ganzes VPN ausschalten</);
    assert.match(html, />Alle ausschalten</);
    assert.doesNotMatch(render(view, 'ddnsone', false), /einzeln schalten/);
  }
  assert.match(render('VpnCard', 'ddnsone'), /DuckDNS läuft Ausgeschaltet: duckdns_garten/);
  assert.match(render('VpnCard', 'missing'), /per SSH auf den Router/);
});

test('"Experte": the button stands in the line, also for an access the running tunnel does not know', () => {
  const html = renderToStaticMarkup(React.createElement(M.VpnView, { api: M.createMockVpnApi('ddnsone', true), initial: M.mockVpn('ddnsone') }));
  const line = name => html.split('<tr ').find(l => l.includes(`scope="row">${name}`));
  assert.match(line('Ferienhaus'), /aria-label="VPN-Zugang Ferienhaus ausschalten".*verbunden/s);
  assert.match(line('Laptop'), /switch-line--off.*aria-label="VPN-Zugang Laptop einschalten".*dieselbe Adresse wie Ferienhaus.*ausgeschaltet/s);
  assert.match(line('duckdns_garten'), /aria-label="DuckDNS duckdns_garten einschalten"/);
  assert.doesNotMatch(html, /remote-ports/);
  assert.match(render('VpnView', 'off'), /Laptop/);
});

test('a single entry needs no second button; with all of them off there is none for all', () => {
  const card = entries => {
    const data = M.mockVpn('ddns');
    data.routers[0].tunnels.length = 0;
    Object.assign(data.routers[0].ddns, { entries: entries(data.routers[0].ddns.entries), state: 'off' });
    return text(renderToStaticMarkup(React.createElement(M.VpnCard, { api: M.createMockVpnApi('ddns', true), initial: data })));
  };
  assert.doesNotMatch(card(e => e.slice(0, 1)), /einzeln/);
  const html = card(e => e.map(x => ({ ...x, enabled: false, state: 'off' })));
  assert.match(html, /einzeln/);
  assert.doesNotMatch(html, /Alle einschalten/);
});

test('"Einfach": no card without a VPN or before the first answer', () => {
  assert.equal(render('VpnCard', 'none'), '');
  assert.equal(renderToStaticMarkup(React.createElement(M.VpnCard, { api: M.createMockVpnApi('usual', true) })), '');
});

test('several tunnels are named with their router', () => {
  const html = render('VpnCard', 'two');
  assert.match(html, /wg0 auf Hauptrouter/);
  assert.match(html, /wg_buero auf Werkstatt/);
  assert.match(render('VpnView', 'two'), /Nicht bekannt, ob es dort WireGuard gibt: Alter Router/);
});

test('an unknown handshake is never called connected or not connected', () => {
  const [router] = M.mockVpn('usual').routers;
  const [tunnel] = router.tunnels;
  const odd = { ...tunnel.peers[0], connected: null, last_handshake: null };
  assert.equal(M.stateText(odd), 'unbekannt');
  assert.equal(M.lastText(odd, 0), 'unbekannt');
  assert.equal(M.tunnelHead({ ...tunnel, peers: [odd] }).tone, 'unknown');
  assert.match(M.tunnelHead({ ...tunnel, peers: [tunnel.peers[0], odd] }).advice, /1 Gegenstelle ist es nicht bekannt/);
});

test('age of the last handshake', () => {
  const p = ago => ({ never: false, last_handshake: 1_000_000 - ago });
  const at = ago => M.lastText(p(ago), 1_000_000);
  assert.deepEqual([-5, 59, 60, 3599, 3600, 86_400, 200_000].map(at),
    ['vor 0 Sek.', 'vor 59 Sek.', 'vor 1 Min.', 'vor 59 Min.', 'vor 1 Std.', 'vor 1 Tag', 'vor 2 Tagen']);
});

test('"Experte": figures for all, addresses for administrators only', () => {
  const admin = render('VpnView', 'usual');
  for (const s of ['2 von 4 verbunden', 'Port 51820', 'vor 42 Sek.', '8,4 GB', '198.51.100.11:51820', '192.0.2.12/32', 'noch nie', 'Ohne Namen 4 (Bsp14Key0…)']) {
    assert.ok(admin.includes(s), s);
  }
  const user = render('VpnView', 'usual', false);
  assert.match(user, /8,4 GB/);
  assert.match(user, /Ohne Namen 4 Zustand nicht verbunden/);
  assert.doesNotMatch(user, /198\.51|192\.0\.2|Key0|51820|Endpunkt/);
});

test('"Experte": without a VPN the tab says so', () => {
  assert.match(render('VpnView', 'none'), /Auf keinem Router wurde ein WireGuard-Tunnel gefunden/);
});

test('the tab exists once the panel hands over its client, which only reads', async () => {
  assert.ok(!M.getEnterpriseTabs().some(t => t.id === 'vpn'));
  M.installVpn(M.createMockVpnApi('usual', true));
  assert.equal(M.getEnterpriseTabs().find(t => t.id === 'vpn')?.title, 'VPN & DynDNS');
  const calls = [];
  const hass = { callApi: async (...args) => { calls.push(args); return M.mockVpn(); } };
  await M.createVpnApi(() => hass).load();
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [['GET', 'openwrt_topology/vpn']]);
});

test('a new device: only administrators, a hint while it is switched off', () => {
  assert.match(render('VpnCard', 'idle'), /Neues Handy oder Laptop .* Name des Geräts .* QR-Code erstellen .* Tablet Beispiel/);
  assert.match(render('VpnView', 'idle'), /QR-Code erstellen/);
  const off = render('VpnCard', 'usual');
  assert.match(off, /ab Werk ausgeschaltet/);
  assert.doesNotMatch(off, /QR-Code erstellen/);
  assert.doesNotMatch(render('VpnCard', 'idle', false), /Neues Handy|Tablet/);
  assert.match(render('VpnCard', 'off'), /Schalte das VPN zuerst ein/);
});

test('the code is shown with a warning, the key never as text', async () => {
  const device = await M.createMockVpnApi('idle', true).addDevice({ name: 'Handy', host: 'a.example.org' });
  const html = renderToStaticMarkup(React.createElement(M.DeviceAccess, { device, onHide: () => {} }));
  assert.match(html, /<svg[^>]*QR-Code für Handy/);
  assert.match(text(html), /Zeige diesen Code niemandem/);
  assert.doesNotMatch(text(html), /PrivateKey|xxxx/);
});

test('a refused device is said in plain words', () => {
  assert.match(M.deviceErrorText(new M.TopologyFetchError('x', 409, 'tunnel_is_client')), /führt nach draußen/);
  assert.match(M.deviceErrorText(new M.TopologyFetchError('x', 500, 'other')), /nicht geklappt/);
  assert.match(M.deviceErrorText(new Error('raw')), /nicht geklappt/);
});

test('requests for a device go to their own routes', async () => {
  const calls = [];
  const api = M.createVpnApi(() => ({ callApi: async (...args) => { calls.push(args); return {}; } }));
  await api.addDevice({ router: 'gw', tunnel: 'wg0', name: 'a', host: 'b.example.org', everything: false });
  await api.removeDevice({ router: 'gw', id: 'x' });
  assert.deepEqual(calls.map(c => [c[0], c[1]]), [['POST', 'openwrt_topology/vpn/devices'], ['POST', 'openwrt_topology/vpn/devices/remove']]);
});
