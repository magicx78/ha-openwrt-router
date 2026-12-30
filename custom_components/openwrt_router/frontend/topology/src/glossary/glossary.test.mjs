// Glossary: one source of explanations, tappable terms (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { isMock, messagesOfFile, srcPath } from '../../i18n/transform.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const src = join(here, '..');
const outFile = join(here, '../../node_modules/.cache/glossary-test/bundle.mjs');
const h = React.createElement;

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './terms';",
        "export * from './Glossary';",
        "export * from './words';",
        "export { PanelRoot } from '../simple/PanelRoot';",
        "export { SettingsView } from '../components/SettingsView';",
        "export { DetailPanel } from '../components/DetailPanel';",
        "export { MOCK_DATA } from '../mockData';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const render = (node, language) => renderToStaticMarkup(h(M.GlossaryProvider, { language }, node));

test('every term has a title and a text in German and English', () => {
  assert.ok(M.TERM_IDS.length >= 40);
  for (const id of M.TERM_IDS) {
    const [de, en] = [M.termText(id, 'de'), M.termText(id, 'en')];
    for (const t of [de, en]) {
      assert.ok(t.title && t.text, id);
      assert.ok(t.text.length <= 260 && (t.tip ?? '').length <= 160, `${id}: too long for a phone`);
    }
    assert.notEqual(de.text, en.text, id);
    assert.equal(Boolean(de.tip), Boolean(en.tip), `${id}: tip in one language only`);
  }
});

test('related terms exist and never point to the term itself', () => {
  for (const id of M.TERM_IDS) {
    for (const r of M.relatedTerms(id)) {
      assert.ok(M.TERM_IDS.includes(r), `${id} -> ${r}`);
      assert.notEqual(r, id);
    }
  }
});

test('a label belongs to one term, and the panel still uses it', () => {
  const code = readdirSync(src, { recursive: true })
    .filter(f => /\.tsx?$/.test(f) && !f.startsWith('glossary'))
    .map(f => readFileSync(join(src, f), 'utf8')).join('\n');
  const seen = new Map();
  for (const id of M.TERM_IDS) {
    for (const label of M.termLabels(id)) {
      const key = label.toLowerCase();
      assert.ok(!seen.has(key), `"${label}" in ${seen.get(key)} and ${id}`);
      seen.set(key, id);
      assert.ok(code.includes(label), `"${label}" (${id}) is no longer in the panel`);
    }
  }
});

test('labels: exact, a bracket at the end is ignored, nothing is guessed', () => {
  assert.equal(M.termForLabel('VLAN'), 'vlan');
  assert.equal(M.termForLabel('Paketverlust (24 Std.)'), 'packet-loss');
  assert.equal(M.termForLabel('Ping (8.8.8.8)'), 'ping');
  assert.equal(M.termForLabel('Name'), null);
  assert.equal(M.termForLabel('Signalmast'), null);
});

test('language: German for de and unset, English for everything else', () => {
  for (const l of ['de', 'de-CH', 'DE', undefined, null, '']) assert.equal(M.glossaryLang(l), 'de', String(l));
  for (const l of ['en', 'en-GB', 'fr', 'den']) assert.equal(M.glossaryLang(l), 'en', l);
});

test('a known label is a button, an unknown one and one without a provider stay text', () => {
  const html = render(h(M.TermLabel, { text: 'VLAN' }));
  assert.match(html, /^<button type="button" class="term" aria-haspopup="dialog" title="Erklärung anzeigen">VLAN<\/button>$/);
  assert.match(render(h(M.TermLabel, { text: 'VLAN' }), 'en'), /title="Show explanation"/);
  assert.equal(render(h(M.TermLabel, { text: 'Name' })), 'Name');
  assert.equal(renderToStaticMarkup(h(M.TermLabel, { text: 'VLAN' })), 'VLAN');
  assert.equal(renderToStaticMarkup(h(M.TermList, {})), '');
});

test('two terms in one label are two buttons, the text stays the same', () => {
  const html = render(h(M.TermLabel, { text: 'Band · SSID' }));
  assert.equal(html.match(/<button/g).length, 2);
  assert.equal(html.replace(/<[^>]+>/g, ''), 'Band · SSID');
});

test('the explanation is a labelled dialog with text, tip, related terms and a close button', () => {
  const html = renderToStaticMarkup(h(M.TermDialog, { id: 'dbm', trigger: null, lang: 'de', onSelect() {}, onClose() {} }));
  assert.match(html, /<dialog[^>]*lang="de"[^>]*aria-labelledby="term-dialog-title"/);
  assert.ok(html.includes(M.termText('dbm', 'de').text) && html.includes(M.termText('dbm', 'de').tip));
  assert.match(html, /Dazu passt:/);
  assert.match(html, />Schließen<\/button>/);
});

test('"Einfach" and "Einst." list every term', () => {
  const count = html => html.match(/class="term-chip"/g)?.length ?? 0;
  assert.equal(count(renderToStaticMarkup(h(M.PanelRoot, { data: M.MOCK_DATA, isAdmin: false }))), M.TERM_IDS.length);
  assert.equal(count(render(h(M.SettingsView, {}))), M.TERM_IDS.length);
});

test('the detail of a device explains signal, dBm and MAC', () => {
  const data = { ...M.MOCK_DATA.clients.find(c => c.isWifiClient !== false), connectionType: 'wireless' };
  const html = render(h(M.DetailPanel, { entity: { type: 'client', data, apName: 'AP' }, onClose() {} }));
  for (const word of ['Signal', 'dBm', 'MAC', 'Band', 'IP']) assert.match(html, new RegExp(`class="term"[^>]*>${word}<`), word);
});

test('no term button inside another button', () => {
  for (const isAdmin of [true, false]) {
    const html = renderToStaticMarkup(h(M.PanelRoot, { data: M.MOCK_DATA, isAdmin }));
    let open = 0;
    for (const [tag] of html.matchAll(/<\/?button\b/g)) {
      open += tag === '<button' ? 1 : -1;
      assert.ok(open <= 1, 'nested button');
    }
  }
});

test('words in running text: whole words, no names, both languages', () => {
  assert.deepEqual(M.termsIn('Nutze ein VPN (WireGuard).'), ['vpn', 'wireguard']);
  assert.deepEqual(M.termsIn('Port 631 · TCP'), ['network-port']);
  assert.deepEqual(M.termsIn('Beispiel-Gateway · aP-Mesh · Export'), []);
  assert.deepEqual(M.termsIn('Am meisten los auf Kanal 36, 5 GHz'), ['channel', 'band']);
  assert.deepEqual(M.termsIn('most in use: channel 36; Backup'), ['channel', 'backup']);
  assert.deepEqual(M.termsIn('Dein WLAN läuft.'), []);
  assert.deepEqual(M.termsIn('Am Gateway, per Mesh'), ['gateway', 'mesh']);
  assert.deepEqual(M.termsIn('dem Router fehlen Rechte (rpcd-ACL)'), ['acl']);
});

test('no lookbehind in the source: Safari before 16.4 would load nothing at all', () => {
  const bad = readdirSync(src, { recursive: true }).map(String).filter(f => /\.tsx?$/.test(f) && /\(\?<[!=]/.test(readFileSync(join(src, f), 'utf8')));
  assert.deepEqual(bad, []);
});

/** Every file "Einfach" is made of; dialogs it shares with "Experte" stay out. */
function simpleFiles() {
  const seen = new Set();
  const next = [join(src, 'simple/SimpleView.tsx')];
  while (next.length > 0) {
    const file = next.pop();
    if (seen.has(file) || isMock(file)) continue;
    seen.add(file);
    for (const [, path] of readFileSync(file, 'utf8').matchAll(/^import (?!type)[^;]*? from '(\.[^']+)'/gms)) {
      const found = ['', '.ts', '.tsx'].map(end => resolve(dirname(file), path + end)).find(f => /\.tsx?$/.test(f) && existsSync(f));
      if (found) next.push(found);
    }
  }
  return [...seen].filter(f => !/src\/(enterprise|glossary)\//.test(srcPath(f)));
}

test('"Einfach": an abbreviation is explained, or everybody knows it', () => {
  // Known from everyday life, names of products, and what the sentence itself explains.
  const everyday = new Set(['WLAN', 'WLANs', 'QR', 'PDF', 'PC', 'HD', 'KB', 'MB', 'GB', 'TB', 'OK', 'DSL', 'USB', 'NAS',
    'OpenWrt', 'OpenVPN', 'PlayStation', 'TeamSpeak', 'FRITZ', 'DE', 'CSV', 'URL', 'CGNAT', 'DFS', 'KRACK', 'ICMP', 'PMP', 'NAT', 'PPPoE']);
  // Shown in "Experte" only, or no text at all.
  const notHere = new Set(['ACCEPT', 'AP', 'APs', 'AbortError', 'ESP', 'GET', 'POST', 'HA', 'HTTP', 'LI', 'LLDP', 'NTP', 'PMK', 'PoE', 'RX', 'TX',
    'SAE', 'SE', 'SQM', 'US', 'UTC', 'WIFI', 'TopologyFetchError']);
  const unknown = new Map();
  const files = simpleFiles();
  assert.ok(files.length > 60, 'the imports of SimpleView are followed');
  for (const file of files) {
    for (const { key } of messagesOfFile(file)) {
      for (const [word] of key.matchAll(/[\p{L}\d]*\p{Lu}[\p{L}\d]*\p{Lu}[\p{L}\d]*/gu)) {
        if (everyday.has(word) || notHere.has(word) || M.termsIn(`1 ${word}`).length > 0 || /^[A-Z]+_/.test(key)) continue;
        unknown.set(word, `${srcPath(file)}: ${key.slice(0, 80)}`);
      }
    }
  }
  assert.deepEqual(Object.fromEntries(unknown), {}, 'explain it in glossary/terms.ts and words.ts, or say it in plain words');
});
