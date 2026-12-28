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
    if (data.counts.auto > 0) assert.ok(simple.includes(`${data.counts.auto} Änderungen`));
    else assert.ok(simple.includes('Im Moment nichts'));
  }
});

test('the simple card has no button and says that nothing is changed', () => {
  const html = renderToStaticMarkup(React.createElement(M.TuneCard, { api: M.createMockTuneApi(true), initial: M.MOCK_TUNE_AUTO }));
  assert.doesNotMatch(html, /<button/);
  assert.match(text(html), /automatische Kanalwahl ist ausgeschaltet\. Es wird nichts an den Routern verändert/);
  assert.doesNotMatch(text(html), /dBm|DFS|phy\d/);
});

test('expert: every step has its reasons and a way back; the automation is off', () => {
  const out = render('TuneView', M.MOCK_TUNE_AUTO);
  assert.match(out, /1\. AP Keller, 2,4 GHz: Kanal 1 → 6/);
  assert.match(out, /Radarkanal \(DFS\)/);
  assert.match(out, /Mesh-Verbindung/);
  assert.match(out, /zurück auf Kanal 36/);
  assert.match(out, /Automatische Kanalwahl .*ausgeschaltet/);
  assert.match(out, /Automatische Kanalwahl einschalten/);
  assert.match(out, /Kanal 1 .*4 WLANs, stärkstes -52 dBm/);
  assert.match(out, /Nachbar-WLANs suchen/);
  for (const s of M.MOCK_TUNE_AUTO.steps) for (const r of s.reasons) assert.ok(M.REASON_TEXT[r], r);
});

test('with the radio analysis off both views say how to switch it on', () => {
  for (const view of ['TuneCard', 'TuneView']) {
    assert.match(render(view, M.MOCK_TUNE_ADMIN), /Geräte &amp; Dienste → OpenWrt Router → Konfigurieren|Geräte & Dienste → OpenWrt Router → Konfigurieren/);
    assert.doesNotMatch(render(view, M.MOCK_TUNE_AUTO), /Die ist im Moment ausgeschaltet/);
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

test('the tab is registered; no file renders HTML or logs', () => {
  M.installTune(M.createMockTuneApi(true));
  assert.ok(M.getEnterpriseTabs().some(t => t.id === 'wifitune' && t.title === 'WLAN-Abstimmung'));
  for (const name of readdirSync(here).filter(f => /\.(ts|tsx)$/.test(f))) {
    const src = readFileSync(join(here, name), 'utf8');
    assert.doesNotMatch(src, /dangerouslySetInnerHTML|\binnerHTML\b|console\./, name);
    assert.doesNotMatch(src, /localStorage|sessionStorage/, name);
  }
  const api = readFileSync(join(here, 'tuneApi.ts'), 'utf8');
  assert.equal((api.match(/'POST'/g) ?? []).length, 4, "the neighbour scan, two switches and one run");
});

test('automatic channel choice: every state has plain words, and only an admin gets the switch', () => {
  const withAuto = (data, patch) => ({ ...data, automation: { ...data.automation, ...patch } });
  const on = withAuto(M.MOCK_TUNE_AUTO, { state: 'on', enabled: true });
  assert.match(render('TuneCard', on), /stellt nachts um 03:30 Uhr höchstens ein Funkmodul um/);
  assert.match(render('TuneView', on), /Jetzt einen Schritt ausführen/);
  assert.match(render('TuneView', on), /Ausschalten/);
  // switched on, but nothing safe to do: says so instead of promising a change
  const idle = withAuto(M.MOCK_TUNE_ADMIN, { state: 'on', enabled: true });
  for (const view of ['TuneCard', 'TuneView']) assert.match(render(view, idle), /keinen Kanalwechsel, den sie sicher selbst machen kann/);
  assert.doesNotMatch(render('TuneView', idle), /Jetzt einen Schritt ausführen/);
  const paused = withAuto(M.MOCK_TUNE_AUTO, {
    state: 'paused', enabled: true, paused: 'rolled_back',
    runs: [{ at: 1_798_400_000, trigger: 'night', result: 'rolled_back', applied: 0, journal: [{ router: 'AP Keller', radio: 'phy0', from: 1, to: 6, outcome: 'rolled_back' }] }],
  });
  assert.match(render('TuneCard', paused), /pausiert, weil ein Kanalwechsel nicht geklappt hat/);
  const out = render('TuneView', paused);
  assert.match(out, /Wieder einschalten/);
  assert.match(out, /der alte Kanal ist wieder eingestellt · AP Keller phy0: Kanal 1 → 6/);
  const locked = withAuto(M.MOCK_TUNE_AUTO, { state: 'locked', released: false });
  assert.match(render('TuneView', locked), /in dieser Version gesperrt/);
  assert.doesNotMatch(render('TuneView', locked), /einschalten …/);
  const guest = withAuto(M.MOCK_TUNE_AUTO, { can_switch: false });
  assert.doesNotMatch(render('TuneView', guest), /Automatische Kanalwahl einschalten/);
  assert.match(render('TuneView', guest), /kann nur ein Administrator/);
  for (const code of ['done', 'nothing_to_do', 'fleet_incomplete', 'state_changed', 'rolled_back', 'rollback_failed', 'write_refused']) {
    assert.notEqual(M.autoResult(code), 'unbekanntes Ergebnis', code);
  }
});

test('a narrower channel is a step of its own: channel stays, width and way back are named', async () => {
  const out = render('TuneView', M.MOCK_TUNE_WIDE);
  assert.match(out, /1\. ap3, 5 GHz: Kanal 60 bleibt, Breite 160 → 80 MHz/);
  assert.match(out, /schmalerer Kanal/);
  assert.match(out, /zurück auf 160 MHz/);
  assert.match(out, /kostet aber Spitzentempo/);
  assert.match(out, /Sichere Schritte im Moment.*4/);
  const api = M.createMockTuneApi(true, 'wide');
  await api.setAuto(true);
  const after = await api.runAuto();
  assert.equal(M.journalText(after.runs[0].journal[0]), 'ap3 phy1: Kanal 60, Breite 160 → 80 MHz');
  assert.equal(M.journalText({ router: 'a', radio: 'phy0', from: 1, to: 6, outcome: 'applied' }), 'a phy0: Kanal 1 → 6');
  assert.match(M.AUTO_WIDTH_WARNING, /160 MHz breites 5-GHz-Funkmodul auf 80 MHz/);
});

test('the client has exactly three POSTs, all for administrators on the server', async () => {
  const calls = [];
  const hass = { callApi: async (method, path, body) => { calls.push([method, path, body]); return {}; } };
  const api = M.createTuneApi(() => hass);
  await api.setAuto(true);
  await api.runAuto();
  assert.deepEqual(calls, [
    ['POST', 'openwrt_router/enterprise/wifi/tuning/automation', { enabled: true }],
    ['POST', 'openwrt_router/enterprise/wifi/tuning/automation/run', {}],
  ]);
});

test('roaming check: one sentence for everybody, every rule with its routers for the expert', () => {
  const simple = render('TuneCard', M.MOCK_TUNE_AUTO);
  assert.match(simple, /Wechsel zwischen den Routern \(Roaming\) 2 WLANs mit Hinweisen für eine Fachperson/);
  assert.doesNotMatch(simple, /802\.11|Mobility|Zuhause/);
  const expert = render('TuneView', M.MOCK_TUNE_AUTO);
  assert.match(expert, /Roaming-Prüfung je WLAN/);
  assert.match(expert, /WLAN „Zuhause“ passt nicht/);
  assert.match(expert, /Schneller Wechsel \(802\.11r\) fehlt auf einem Teil der Stationen.*Betrifft: AP Büro · AP Dach/);
  assert.match(expert, /Schlüssel-Nachrichten werden nicht wiederholt.*Betrifft alle Router dieses WLANs/);
  assert.match(expert, /3 Regeln geprüft und in Ordnung/);
  assert.match(expert, /WLAN „Geräte“ nicht eingerichtet/);
});

test('roaming check: no name without the right to see it, nothing without the answer', () => {
  const roaming = { ...M.MOCK_TUNE_AUTO.roaming, networks: M.MOCK_TUNE_AUTO.roaming.networks.map(n => ({ ...n, name: null })) };
  const out = render('TuneView', { ...M.MOCK_TUNE_AUTO, roaming });
  assert.match(out, /WLAN 1 passt nicht/);
  assert.doesNotMatch(out, /Zuhause|Werkstatt/);
  const { roaming: _gone, ...old } = M.MOCK_TUNE_AUTO;
  assert.doesNotMatch(render('TuneView', old), /Roaming-Prüfung/);
  assert.equal(M.roamLine(old), null);
  const counts = { fault: 0, hint: 0, unknown: 0, ok: 0, off: 0 };
  const net = M.MOCK_TUNE_AUTO.roaming.networks;
  assert.equal(M.roamLine({ ...old, roaming: { networks: net, counts: { ...counts, ok: 2 } } }), 'Eingerichtet, die Einstellungen der Router passen zusammen');
  assert.equal(M.roamLine({ ...old, roaming: { networks: net, counts: { ...counts, off: 2 } } }), 'Nicht eingerichtet');
  assert.equal(M.roamLine({ ...old, roaming: { networks: net, counts: { ...counts, unknown: 1, ok: 1 } } }), 'Nicht bei allen Routern lesbar');
});

test('roaming check: every rule the backend knows has its own words', () => {
  const ids = ['fast_everywhere', 'domain', 'encryption', 'ft_keys', 'ft_path', 'deadline', 'mfp', 'neighbours_everywhere', 'hints_everywhere', 'hint_option', 'steering', 'old_wpa', 'key_retries', 'old_key_lists'];
  const source = readFileSync(join(here, '../../../../roaming_check.py'), 'utf8');
  const known = [...source.matchAll(/^CHECK_[A-Z_]+: Final = "([a-z_]+)"/gm)].map(m => m[1]);
  assert.deepEqual([...known].sort(), [...ids].sort());
  for (const id of ids) {
    assert.notEqual(M.roamCheckText({ id, state: 'hint', routers: [] })[0], 'Weiterer Hinweis', id);
  }
});
