// The assistant for port forwards: ports per service, the way through it, words for what the router says.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/portassist-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './assistModel';", "export * from './assistApi';", "export * from './assistMock';", "export * from './services';",
        "export * from './PortAssistant';", "export * from './PortTools';", "export * from './PortForm';", "export { TopologyFetchError } from '../api';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const html = (component, props) => renderToStaticMarkup(React.createElement(component, props));
const noop = () => {};
const draft = (parts, ip = '192.168.1.10') => ({ name: 'Beispiel', ip, parts });
const tcp = outside => ({ protocols: ['tcp'], outside });
const line = extra => ({ key: 'k', origin: 'redirect', section: 'ha_port_00000001_0', name: 'Beispiel', enabled: true, silent: false, switch: 'switch.x', group: 'ha_port_00000001', form: { ip: '192.168.1.30', protocols: ['tcp'], outside: '80', inside: '8080', source: '' }, ...extra });

test('every service has ports the backend takes, and its own tile', () => {
  const services = M.servicesFor(M.mockInfo());
  assert.equal(new Set(services.map(s => s.id)).size, services.length);
  for (const s of services) {
    assert.ok(s.title && s.hint && s.ask.endsWith('?'), s.id);
    if (s.id === 'other') continue;
    assert.ok(s.parts.length > 0 && s.parts.length <= 8 && s.name.length <= 40, s.id);
    // only a single port can be moved to another one outside
    if (s.movable) assert.equal(s.parts.length, 1, s.id);
    for (const p of s.parts) assert.ok(M.parsePorts(p.outside, p.protocols), `${s.id} ${p.outside}`);
    // the same port of the same protocol is asked for once
    const taken = s.parts.flatMap(p => p.protocols.map(x => `${x}${p.outside}`));
    assert.equal(new Set(taken).size, taken.length, s.id);
  }
});

test('Home Assistant comes with its own port, and without https with a clear word', () => {
  const at = ha => M.servicesFor(M.mockInfo({ home_assistant: { ip: '192.168.1.10', cloud: false, ...ha } }))[0];
  const plain = at({ port: 8124, https: false });
  assert.deepEqual(plain.parts, [tcp('8124')]);
  assert.match(plain.why, /ohne https/);
  assert.equal(at({ port: 443, https: true }).scheme, 'https');
  assert.doesNotMatch(at({ port: 443, https: true }).why, /ohne https/);
});

test('the risky ones show the safe way first, the others do not', () => {
  const [router] = M.mockInfo().routers;
  const way = id => M.stepsFor(router, M.servicesFor(M.mockInfo()).find(s => s.id === id));
  for (const id of ['home_assistant', 'jellyfin', 'nas', 'remote_desktop', 'camera', 'ssh']) assert.ok(way(id).includes('safe'), id);
  assert.deepEqual(way('playstation'), ['service', 'device', 'time', 'check', 'done']);
  assert.deepEqual(way('other'), ['service', 'ports', 'device', 'time', 'check', 'done']);
  assert.equal(M.stepsFor({ ...router, allowed: false }, null)[0], 'allow');
});

test('ports as people type them', () => {
  assert.deepEqual(M.parsePorts('8123', ['tcp']), [tcp('8123')]);
  assert.deepEqual(M.parsePorts(' 80, 5000-5010 ', ['tcp']), [tcp('80'), tcp('5000-5010')]);
  assert.deepEqual(M.parsePorts('7-7', ['tcp']), [tcp('7')]);
  for (const bad of ['', '0', '65536', '10-5', 'http', '80/tcp', '1,2,3,4,5,6,7,8,9']) assert.equal(M.parsePorts(bad, ['tcp']), null, bad);
});

test('the check: the worst first, and nothing is claimed that was not found', () => {
  const texts = extra => M.findings(M.mockCheck(extra), null);
  assert.equal(texts({ conflicts: [{ name: 'Alt', origin: 'redirect', enabled: false, ports: '80' }] })[0].tone, 'bad');
  assert.match(texts({ upstream: 'cgnat' })[0].text, /teilt sich deine Internet-Adresse/);
  assert.match(texts({ fixed_address: { state: 'other', ip: '192.168.1.77' } }).map(f => f.text).join(' '), /192\.168\.1\.77 fest eingetragen/);
  const good = texts({ upstream: 'none', fixed_address: { state: 'fixed', ip: null } });
  assert.ok(good.every(f => f.tone === 'ok'));
  // UDP cannot be asked: no word about an answer
  assert.ok(!texts({ answers: null }).some(f => /antwortet/.test(f.text)));
  assert.ok(texts({ answers: false }).some(f => /antwortet gerade nichts/.test(f.text)));
  // unknown is no "fine"
  assert.ok(texts({}).some(f => f.tone === 'warn' && /weiß das Panel nicht/.test(f.text)));
});

test('the address from outside: a name before a number, never the private one', () => {
  const [router] = M.mockInfo().routers;
  const [ha] = M.servicesFor(M.mockInfo());
  assert.equal(M.outsideAddress(draft([tcp('8123')]), ha, router, null), 'http://beispiel.duckdns.org:8123');
  assert.equal(M.outsideAddress(draft([tcp('443'), tcp('80')]), { ...ha, scheme: 'https' }, router, null), 'https://beispiel.duckdns.org');
  assert.equal(M.outsideAddress(draft([tcp('25565')]), null, router, null), 'beispiel.duckdns.org:25565');
  assert.equal(M.outsideAddress(draft([tcp('3478-3480')]), null, router, null), 'beispiel.duckdns.org');
  const bare = { ...router, hosts: [] };
  assert.equal(M.outsideAddress(draft([tcp('80')]), null, bare, M.mockCheck()), null);
  assert.equal(M.outsideAddress(draft([tcp('8080')]), null, bare, M.mockCheck({ upstream: 'none', wan_ip: '203.0.113.20' })), '203.0.113.20:8080');
});

test('another outside port keeps the inside one', () => {
  assert.deepEqual(M.movedTo(draft([tcp('8123')]), 8124).parts, [{ protocols: ['tcp'], outside: '8124', inside: '8123' }]);
});

test('what was made together is removed together, foreign ones alone', () => {
  const [a, b] = [line({ section: 'g_0', name: 'PlayStation 3478-3480 TCP', group: 'g' }), line({ section: 'g_1', name: 'PlayStation 3478-3479 UDP', group: 'g' })];
  const [c, d] = [line({ section: 'cfg01', name: 'Alt 80 TCP', group: null }), line({ section: 'cfg02', group: null })];
  assert.deepEqual(M.accessOf(a, [a, b, c, d]), { sections: ['g_0', 'g_1'], name: 'PlayStation' });
  assert.deepEqual(M.accessOf(c, [a, b, c, d]), { sections: ['cfg01'], name: 'Alt 80 TCP' });
});

test('Home Assistant leads the devices, also when no router lists it', () => {
  const info = M.mockInfo({ devices: [{ ip: '192.168.1.20', mac: '02:00:00:00:00:20', hostname: 'beispiel-pc' }] });
  assert.deepEqual(M.devicesFor(info).map(d => d.label), ['Home Assistant (dieses hier)', 'beispiel-pc']);
});

test('the first page asks for the permission where it is missing', () => {
  const page = info => html(M.PortAssistant, { api: {}, info, onChanged: noop, onClose: noop });
  assert.match(page(M.mockInfo()), /Was möchtest du von unterwegs erreichen\?.*Home Assistant.*Etwas anderes/s);
  const info = M.mockInfo();
  info.routers[0].allowed = false;
  assert.match(page(info), /Darf das Panel Zugänge anlegen\?.*Ja, erlauben/s);
});

test('the box in front: every protocol gets its own line, with the address to choose', () => {
  const out = html(M.UpstreamSteps, { draft: draft([{ protocols: ['tcp', 'udp'], outside: '3074' }, { protocols: ['udp'], outside: '3478-3479' }]), wanIp: '192.168.178.20' });
  assert.match(out, /192\.168\.178\.20/);
  assert.equal(out.split('<tbody>')[1].split('</tbody>')[0].match(/<tr/g).length, 3);
  assert.match(out, /<td>UDP<\/td><td>3478<\/td><td>3479<\/td><td>3478<\/td>/);
});

test('buttons: change only what the panel understands, the form only with the permission', () => {
  const tools = extra => html(M.ToolButtons, { line: line(extra), open: false, onOpen: noop, change: true });
  assert.match(tools({}), /Beispiel ändern.*Beispiel löschen/s);
  assert.doesNotMatch(tools({ form: null }), /ändern/);
  const start = info => html(M.NewAccess, { api: {}, info, expert: true, onChanged: noop });
  assert.match(start(M.mockInfo()), /Selbst eintragen/);
  const info = M.mockInfo();
  info.routers[0].allowed = false;
  info.routers[0].removed = [{ id: 'r1', name: 'Alt', at: 1798000000 }];
  assert.doesNotMatch(start(info), /Selbst eintragen/);
  assert.match(start(info), /Gelöschte Zugänge \(1\).*Alt wiederherstellen/s);
  assert.equal(html(M.NewAccess, { api: {}, info: M.mockInfo({ routers: [] }), onChanged: noop }), '');
});

test('removing a foreign entry or the VPN rule warns', () => {
  const ask = extra => html(M.ToolDialog, { tool: 'remove', api: {}, info: M.mockInfo(), router: 'gw', line: line(extra), all: [], onChanged: noop, onClose: noop });
  assert.doesNotMatch(ask({}), /nicht hier angelegt/);
  assert.match(ask({ group: null }), /nicht hier angelegt/);
  assert.match(ask({ group: null, origin: 'rule' }), /sperrst du dich aus/);
});

test('requests carry exactly the fields the backend knows', async () => {
  const seen = [];
  const hass = { auth: null, callApi: async (method, path, body) => { seen.push([method, path, body]); return {}; } };
  const api = M.createEditApi(() => hass);
  const d = draft([tcp('80')]);
  await api.info();
  await api.create('gw', d, null);
  await api.create('gw', d, 4);
  await api.change('gw', 's', d);
  await api.remove('gw', ['s'], 'N');
  await api.restore('gw', 'r');
  await api.allow('gw');
  assert.ok(seen.every(([, path]) => path === 'openwrt_topology/port_openings/edit'));
  assert.deepEqual(seen.map(([, , body]) => body && Object.keys(body).sort().join()), [
    undefined, 'action,ip,name,parts,router', 'action,hours,ip,name,parts,router', 'action,ip,name,parts,router,section', 'action,name,router,sections', 'action,id,router', 'action,router',
  ]);
});

test('every refusal has words; an unknown one never shows a code', () => {
  const said = (code, status = 409) => M.editErrorText(new M.TopologyFetchError('x', status, code));
  assert.match(said('unsaved_changes'), /Speichere oder verwirf/);
  assert.match(said('port_taken'), /Diesen Port/);
  assert.match(said(undefined, 403), /nur Administratoren/);
  assert.doesNotMatch(said('something_new', 500), /something_new/);
  assert.match(M.editErrorText(new Error('boom')), /nicht geklappt/);
});

test('changing a forward shows the port of the device, also when it is the one outside', () => {
  const form = { ip: '192.168.1.20', protocols: ['tcp'], outside: '8123', inside: '8123', source: '' };
  const line = { key: 'k', kind: 'redirect', section: 'ha_port_0a0b0c0d_0', name: 'Haus', enabled: true, group: 'ha_port_0a0b0c0d', form };
  const html = renderToStaticMarkup(React.createElement(M.PortForm, { api: {}, info: M.mockInfo(), router: M.mockInfo().routers[0], line, onChanged() {}, onClose() {} }));
  assert.match(html, /Port innen<input[^>]*value="8123"/);
});
