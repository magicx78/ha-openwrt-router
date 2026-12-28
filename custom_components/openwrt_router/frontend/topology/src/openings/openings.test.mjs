// Open ports: wording, honesty about gaps, rights and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/openings-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './openingsModel';",
        "export * from './openingsMock';",
        "export { createOpeningsApi } from './openingsApi';",
        "export { OpeningsCard } from './OpeningsCard';",
        "export { OpeningsView } from './OpeningsView';",
        "export { installOpenings } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const data = (...openings) => ({ routers: [M.mockRouter({ openings })] });
const mock = async scenario => M.createMockOpeningsApi(scenario, true).load();
const render = (View, initial, admin = true) =>
  renderToStaticMarkup(React.createElement(View, { api: M.createMockOpeningsApi('default', admin), initial }));

test('the headline follows the worst opening', () => {
  assert.equal(M.openingsHead(data()).tone, 'ok');
  assert.equal(M.openingsHead(data(M.mockOpening({ risk: 'low' }))).tone, 'ok');
  assert.equal(M.openingsHead(data(M.mockOpening({ risk: 'low' }), M.mockOpening())).tone, 'warn');
  assert.match(M.openingsHead(data(M.mockOpening(), M.mockOpening({ risk: 'high' }))).title, /^Ein Zugang .* riskant$/);
});

test('"nothing open" is only said when everything could be read', async () => {
  assert.equal(M.openingsHead(await mock('none')).title, 'Keine Freigabe eingerichtet');
  assert.equal(M.openingsHead(await mock('nogateway')).tone, 'unknown');
  for (const state of ['unreadable', 'unreachable', 'no_internet_zone', 'no_firewall']) {
    const head = M.openingsHead({ routers: [M.mockRouter({ state })] });
    assert.equal(head.tone, 'unknown', state);
    assert.ok(head.sub, state);
  }
  const upnp = { state: 'on', readable: false, secure: true };
  assert.equal(M.openingsHead({ routers: [M.mockRouter({ upnp })] }).tone, 'unknown');
  // one router unread, the other with a risk: the risk wins, the gap stays visible
  const mixed = { routers: [M.mockRouter({ openings: [M.mockOpening({ risk: 'high' })] }), M.mockRouter({ name: 'Zweiter', state: 'unreachable' })] };
  assert.equal(M.openingsHead(mixed).tone, 'bad');
  assert.ok(M.openingsNotes(mixed).some(n => n.startsWith('Zweiter: ')));
});

test('what limits the answer is said', () => {
  const notes = extra => M.openingsNotes({ routers: [M.mockRouter(extra)] }).join(' ');
  assert.equal(notes({}), '');
  assert.match(notes({ upstream: 'router' }), /Box des Anbieters/);
  assert.match(notes({ upstream: 'cgnat' }), /mehrere Kunden/);
  assert.match(notes({ includes: ['/etc/firewall.user'] }), /eigene Firewall-Skripte/);
  assert.match(notes({ upnp: { state: 'on', readable: true, secure: false } }), /ohne sicheren Modus/);
});

test('names: Home Assistant, host name, address; router and network in words', () => {
  const device = { mac: '02:00:00:00:00:01', ha_name: null, hostname: 'nas', manufacturer: null };
  assert.equal(M.targetName(M.mockOpening({ device })), 'nas');
  assert.equal(M.targetName(M.mockOpening({ device: { ...device, ha_name: 'Speicher' } })), 'Speicher');
  assert.equal(M.targetName(M.mockOpening()), 'Gerät 192.168.1.20');
  assert.equal(M.targetName(M.mockOpening({ target: 'router' })), 'Der Router selbst');
  assert.equal(M.targetName(M.mockOpening({ target: 'network' })), 'Alle Geräte im Heimnetz');
});

test('a service is a guess, and every kind of the backend has its own words', () => {
  const rdp = M.mockOpening({ service: { kind: 'remote_desktop', name: 'RDP' }, reasons: ['service'] });
  assert.equal(M.whatText(rdp), 'Vermutlich die Fernsteuerung des Bildschirms (RDP)');
  assert.match(M.whatText({ ...rdp, sources: ['203.0.113.7'] }), /nur für bestimmte Absender$/);
  const unknown = M.kindText(M.mockOpening());
  for (const kind of [
    'files', 'shell', 'shell_plain', 'mail', 'dns', 'web', 'web_plain', 'admin', 'vpn', 'vpn_old', 'printer', 'camera', 'database',
    'smart_home', 'remote_desktop', 'home_assistant', 'media',
  ]) {
    assert.notEqual(M.kindText(M.mockOpening({ service: { kind, name: 'x' } })).what, unknown.what, kind);
  }
  for (const target of ['router', 'network', 'device']) {
    assert.match(M.whatText(M.mockOpening({ target, inside_ports: null, reasons: ['all_ports'] })), /^(Alles|Das ganze)/);
  }
});

test('ports and protocols: "all" is not "none"', () => {
  assert.equal(M.portText(null, M.mockOpening()), 'alle');
  assert.equal(M.portText(null, M.mockOpening({ protocols: ['esp'] })), '—');
  assert.equal(M.protocolText(M.mockOpening({ protocols: ['all'] })), 'alle');
  assert.equal(M.protocolText(M.mockOpening({ protocols: ['tcp', 'udp'] })), 'TCP, UDP');
});

test('Einfach: plain words, no ports or MAC addresses; risky ones are never hidden', async () => {
  const html = render(M.OpeningsCard, await mock('default'));
  assert.match(html, /Ein Zugang aus dem Internet ist riskant/);
  assert.match(html, /beispiel-pc/);
  assert.doesNotMatch(html, /13389|02:00:00|TCP/);
  const low = n => M.mockOpening({ risk: 'low', name: `Spiel ${n}` });
  const many = render(M.OpeningsCard, data(...[1, 2, 3, 4, 5, 6].map(low), M.mockOpening({ name: 'Wichtig' })));
  assert.match(many, /Wichtig/);
  assert.doesNotMatch(many, /Spiel 6/);
  assert.match(many, /Alle 7 Zugänge anzeigen/);
});

test('Experte: every detail, also what is not evaluated', async () => {
  const html = render(M.OpeningsView, await mock('default'));
  for (const text of ['13389', '3389', 'RDP', '203.0.113.7', 'cfg0f3837', 'UPnP / NAT-PMP', 'Allow-Ping', 'endet in 90 min']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(render(M.OpeningsView, await mock('unreadable')), /luci-app-firewall/);
});

test('administrators only: no card, no tab, no request for others', () => {
  assert.equal(render(M.OpeningsCard, null, false), '');
  const has = () => M.getEnterpriseTabs().some(t => t.id === 'openings');
  assert.equal(has(), false);
  M.installOpenings(M.createMockOpeningsApi('default', false));
  assert.equal(has(), false);
  M.installOpenings(M.createMockOpeningsApi('default', true));
  assert.equal(has(), true);
});

test('the client reads only, and asks the router again only on request', async () => {
  const calls = [];
  const hass = { user: { is_admin: true }, callApi: async (...args) => { calls.push(args); return { routers: [] }; } };
  const api = M.createOpeningsApi(() => hass);
  await api.load();
  await api.load(true);
  assert.deepEqual(calls.map(c => c.slice(0, 2)), [
    ['GET', 'openwrt_topology/port_openings'],
    ['GET', 'openwrt_topology/port_openings?refresh=1'],
  ]);
});

test('port forwards can be switched where the option is on, else the way there is named', async () => {
  const html = render(M.OpeningsView, await mock('default'));
  // the button stands in the line of the port forward, also for the one that is off
  const lines = html.split('<tr ').slice(1);
  assert.equal(lines.length, 6);
  const line = name => lines.find(l => l.includes(`${name}`));
  assert.match(line('Webseite'), /switch-line--off.*aria-label="Portfreigabe Webseite einschalten".*beispiel-nas.*Ausgeschaltet/s);
  assert.match(line('PC von unterwegs'), /aria-label="Portfreigabe PC von unterwegs ausschalten".*13389.*Riskant/s);
  assert.match(line('Alter Test'), /Der Dienst dahinter antwortet nicht mehr/);
  assert.doesNotMatch(line('Spiel 3074'), /<button/);
  assert.match(html, /Fehlt ein Knopf, ist der Schalter/);
  assert.match(render(M.OpeningsCard, await mock('none')), /Option „Portfreigaben schalten, anlegen und löschen“ einschalten/);
  assert.match(render(M.OpeningsCard, { routers: [M.mockRouter({ switches: [] })] }), /keine Portfreigabe zum Schalten/);
  assert.doesNotMatch(render(M.OpeningsCard, await mock('unreadable')), /<button[^>]*>Ausschalten/);
  assert.match(render(M.OpeningsCard, await mock('default')).split('<details')[0], /Ausgeschaltet · „Webseite“.*aria-label="Portfreigabe Webseite einschalten"/s);
});

test('a button only where it is surely this port forward; none is lost, the order stays', () => {
  const sw = (key, enabled) => ({ key, origin: 'redirect', section: 'x', name: `N${key}`, enabled, silent: false, switch: `switch.${key}` });
  const [a, b] = [M.mockOpening({ id: 'a', key: 'a', name: 'A' }), M.mockOpening({ id: 'b', key: 'b', name: 'B' })];
  const lines = (openings, closed, switches) => M.portLines(M.mockRouter({ openings, closed, switches })).map(l => [l.name, l.on, l.control?.key ?? null]);
  assert.deepEqual(lines([a, b], [], [sw('a', true)]), [['A', true, 'a'], ['B', true, null]]);
  assert.deepEqual(lines([b], [a], [sw('a', false), sw('b', true)]), [['A', false, 'a'], ['B', true, 'b']]);
  // the switch asked the router later than the list, or knows one the list does not
  assert.deepEqual(lines([a], [], [sw('a', false), sw('c', false)]), [['A', false, 'a'], ['Nc', false, 'c']]);
  assert.deepEqual(lines([a], undefined, null), [['A', true, null]]);
});

test('the tiles say what a value means', () => {
  const r = over => M.mockRouter(over);
  const at = { ip: '203.0.113.50', checked_at: 1 };
  const behind = M.addressFact(r({ upstream: 'router', internet_address: at }));
  assert.equal(behind.value, '203.0.113.50');
  assert.match(behind.note, /auch dort eingetragen.*Geprüft am/);
  assert.match(M.addressFact(r({ upstream: 'router', internet_address: null })).value, /private IPv4-Adresse/);
  assert.match(M.ipv6Fact(r({ upstream: 'router', ipv6_state: 'no_answer' })).note, /am Router davor/);
  assert.match(M.ipv6Fact(r({ upstream: 'none', ipv6_state: 'no_answer' })).note, /Anbieter/);
  assert.equal(M.ipv6Fact(r({ ipv6: false, ipv6_state: 'unknown' })).value, 'nicht bekannt');
  const upnp = over => M.upnpFact(r({ upnp: { state: 'on', readable: true, secure: true, openings: [], ...over } }));
  assert.equal(upnp({ state: 'absent' }).good, true);
  assert.equal(upnp({}).good, undefined);
  assert.match(upnp({ secure: false }).note, /sicheren Modus/);
});
