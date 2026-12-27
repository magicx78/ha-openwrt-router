// Fleet Wi-Fi tuning: wording and both views (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/tune-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './tuneModel';",
        "export * from './tuneMock';",
        "export { createTuneApi } from './tuneApi';",
        "export { TuneCard } from './TuneCard';",
        "export { TuneView } from './TuneView';",
        "export { installTune } from './register';",
        "export { getEnterpriseTabs } from '../enterprise/registry';",
        "export { GlossaryProvider } from '../glossary/Glossary';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
    loader: { '.css': 'text' },
    plugins: [{ name: 'inline-css', setup(b) { b.onResolve({ filter: /\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')) })); } }],
  });
  M = await import(pathToFileURL(outFile).href);
});

const text = html => html.replace(/<style>[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const render = (view, data) => text(renderToStaticMarkup(
  React.createElement(M.GlossaryProvider, { language: 'de' }, React.createElement(M[view], { api: M.createMockTuneApi(true), initial: data })),
));

test('headline: never "good" without data, never a promise it cannot keep', () => {
  assert.equal(M.tuneHeadline(M.MOCK_TUNE_UNKNOWN).tone, 'unknown');
  assert.equal(M.tuneHeadline(M.MOCK_TUNE_TUNED).title, 'So gut, wie es geht');
  assert.equal(M.tuneHeadline({ ...M.MOCK_TUNE_TUNED, conflicts: 0 }).title, 'Gut abgestimmt');
  assert.match(M.tuneHeadline(M.MOCK_TUNE_AUTO).text, /^3 Änderungen wären sicher/);
  assert.match(M.tuneHeadline(M.MOCK_TUNE_ADMIN).text, /^2 Überschneidungen ließen sich vermeiden/);
});

test('both views show the same numbers', () => {
  for (const data of [M.MOCK_TUNE_AUTO, M.MOCK_TUNE_ADMIN]) {
    const simple = render('TuneCard', data);
    const expert = render('TuneView', data);
    assert.ok(simple.includes(`${data.conflicts} Überschneidungen`), simple);
    assert.match(expert, new RegExp(`Überschneidungen heute ${data.conflicts} `));
    assert.match(expert, new RegExp(`Sicher automatisch \\(${data.counts.auto}\\)`));
    if (data.counts.auto > 0) assert.ok(simple.includes(`${data.counts.auto} Kanalwechsel`));
    else assert.ok(simple.includes('Im Moment nichts'));
  }
});

test('the simple card has no button and says that nothing is changed', () => {
  const html = renderToStaticMarkup(React.createElement(M.TuneCard, { api: M.createMockTuneApi(true), initial: M.MOCK_TUNE_AUTO }));
  assert.doesNotMatch(html, /<button/);
  assert.match(text(html), /Automatik ist in dieser Version gesperrt/);
  assert.doesNotMatch(text(html), /dBm|DFS|phy\d/);
});

test('expert: every step has its reasons and a way back; the automation is locked', () => {
  const out = render('TuneView', M.MOCK_TUNE_AUTO);
  assert.match(out, /1\. AP Keller, 2,4 GHz: Kanal 1 → 6/);
  assert.match(out, /Radarkanal \(DFS\)/);
  assert.match(out, /Mesh-Verbindung/);
  assert.match(out, /zurück auf Kanal 36/);
  assert.match(out, /Gesperrt\./);
  assert.match(out, /Kanal 1 .*4 WLANs, stärkstes -52 dBm/);
  assert.match(out, /Nachbar-WLANs suchen/);
  for (const s of M.MOCK_TUNE_AUTO.steps) for (const r of s.reasons) assert.ok(M.REASON_TEXT[r], r);
});

test('with the radio analysis off both views say how to switch it on', () => {
  for (const view of ['TuneCard', 'TuneView']) {
    assert.match(render(view, M.MOCK_TUNE_ADMIN), /Geräte &amp; Dienste → OpenWrt Router → Konfigurieren|Geräte & Dienste → OpenWrt Router → Konfigurieren/);
    assert.doesNotMatch(render(view, M.MOCK_TUNE_AUTO), /ausgeschaltet/);
  }
});

test('measured overlaps and advice: same counts in both views, every kind has a text', () => {
  const simple = render('TuneCard', M.MOCK_TUNE_AUTO);
  const expert = render('TuneView', M.MOCK_TUNE_AUTO);
  assert.match(simple, /4 von 9 Überschneidungen sind harmlos, weil sich die Stationen kaum hören\. 3 noch nicht gemessen\./);
  assert.match(expert, /4 von 9 Überschneidungen sind harmlos/);
  assert.match(simple, /6 Hinweise für eine Fachperson/);
  assert.match(expert, /AP Flur phy0 \+ AP Keller phy0 · 2,4 GHz hören sich stark \(-58 dBm\)/);
  assert.match(expert, /5 GHz: mit 80 MHz blieben 1 statt 3 Überschneidungen/);
  assert.match(expert, /Kanal 36 \/ 160 MHz → Kanal 52 \/ 80 MHz/);
  assert.match(expert, /Sendeleistung zwischen 14 und 23 dBm/);
  assert.match(expert, /Client-Steuerung antwortet auf 1 von 6 WLAN-Routern/);
  for (const a of M.MOCK_TUNE_AUTO.advice) assert.notEqual(M.adviceText(a)[0], 'Weiterer Hinweis', a.kind);
  assert.match(render('TuneCard', M.MOCK_TUNE_ADMIN), /Noch nicht gemessen/);
  assert.match(render('TuneView', M.MOCK_TUNE_TUNED), /Kein Hinweis: Schmalere Kanäle/);
  const root = join(here, '../../../..');
  const kinds = [...readFileSync(join(root, 'wifi_balance.py'), 'utf8').matchAll(/^KIND_\w+: Final = "(\w+)"/gm)].map(m => m[1]);
  assert.equal(kinds.length, 7);
  for (const kind of kinds) assert.notEqual(M.adviceText({ area: 'width', kind })[0], 'Weiterer Hinweis', kind);
});

test('a reader who is no admin gets no scan button', () => {
  const out = render('TuneView', { ...M.MOCK_TUNE_ADMIN, can_scan: false });
  assert.doesNotMatch(out, /Nachbar-WLANs suchen/);
  assert.match(out, /nur ein Administrator/);
});

test('every reason and scan code of the backend has a text', () => {
  const root = join(here, '../../../..');
  const reasons = [...readFileSync(join(root, 'wifi_tune.py'), 'utf8').matchAll(/^R_\w+: Final = "(\w+)"/gm)].map(m => m[1]);
  assert.ok(reasons.length >= 10);
  for (const r of reasons) assert.ok(M.REASON_TEXT[r], r);
  for (const code of ['uplink_radio', 'cac_unknown', 'rate_limit_radio', 'rate_limit_router', 'not_reached', 'no_interface', 'failed_before']) {
    assert.ok(M.SCAN_OUTCOME[code], code);
  }
});

test('the tab is registered; no file renders HTML, logs or changes a channel', () => {
  M.installTune(M.createMockTuneApi(true));
  assert.ok(M.getEnterpriseTabs().some(t => t.id === 'wifitune' && t.title === 'WLAN-Abstimmung'));
  for (const name of readdirSync(here).filter(f => /\.(ts|tsx)$/.test(f))) {
    const src = readFileSync(join(here, name), 'utf8');
    assert.doesNotMatch(src, /dangerouslySetInnerHTML|\binnerHTML\b|console\./, name);
    assert.doesNotMatch(src, /localStorage|sessionStorage/, name);
  }
  const api = readFileSync(join(here, 'tuneApi.ts'), 'utf8');
  assert.equal((api.match(/'POST'/g) ?? []).length, 1, 'one POST: the neighbour scan');
});
