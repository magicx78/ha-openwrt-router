// Tests of the Kanalplan logic (node:test). The sample is the backend's
// answer for the fleet of tests/channel_plan_fleet_case.py (made-up MACs,
// no address, no SSID): 11 conflicts, 2 avoidable, 9 unavoidable.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  PLAN_DFS, PLAN_UNVERIFIED, bandSummary, moveText, parseChannelPlan, planKpis, radioNotes,
  suggestionNotes, suggestionSummary,
} from './channelPlanLogic.ts';
import { CHANNEL_PLAN_REAL } from './channelPlanSample.mjs';

const SAMPLE = CHANNEL_PLAN_REAL;

test('parses the real fleet answer', () => {
  const p = parseChannelPlan(SAMPLE);
  assert.equal(p.conflicts, 11);
  assert.equal(p.avoidable, 2);
  assert.equal(p.unavoidable, 9);
  assert.deepEqual(p.meshPairs, [['ap4 phy0', 'ap6 phy1']]);
  const b5 = p.bands.find(b => b.band === '5g');
  assert.equal(bandSummary(b5), '7 Konflikte: 2 vermeidbar, 5 unvermeidbar bei den heutigen Kanalbreiten und der üblichen Kanalliste');
  const checked = { ...b5, suggestion: { ...b5.suggestion, verified: true } };
  assert.ok(bandSummary(checked).endsWith('und den erlaubten Kanälen der Geräte'));
  assert.equal(suggestionSummary(b5.suggestion, 'Vorschlag'), 'Vorschlag: 5 Konflikte bleiben');
  assert.equal(b5.widthVariant.widthMhz, 80);
  assert.equal(b5.widthVariant.conflicts, 2);
});

test('DFS is never shown as safe and unknown allowed channels are unverified', () => {
  const p = parseChannelPlan(SAMPLE);
  for (const b of p.bands) {
    for (const s of [b.suggestion, b.widthVariant].filter(Boolean)) {
      assert.equal(s.verified, false);
      // the unverified note once per suggestion, not once per radio (1.59.13)
      assert.deepEqual(suggestionNotes(s), [PLAN_UNVERIFIED]);
      for (const r of s.radios) {
        const notes = radioNotes(r, s);
        assert.ok(!notes.includes(PLAN_UNVERIFIED));
        assert.equal(notes.includes(PLAN_DFS), r.dfs);
      }
    }
  }
  // a missing dfs flag is not "safe"
  const odd = parseChannelPlan({ bands: [{ band: '5g', suggestion: { radios: [{ router: 'x', radio: 'y', channel: 100 }] } }] });
  assert.equal(odd.bands[0].suggestion.radios[0].dfs, true);
});

test('move text and unchanged radios', () => {
  const p = parseChannelPlan(SAMPLE);
  const gw = p.bands.find(b => b.band === '5g').suggestion.radios.find(r => r.router === 'gateway');
  assert.equal(moveText(gw), 'Kanal 36/160 → 100/160 MHz');
  const b24 = p.bands.find(b => b.band === '2.4g');
  assert.ok(b24.suggestion.radios.every(r => !r.changed));
  assert.equal(moveText(b24.suggestion.radios[0]), 'Kanal 1/20 MHz (bleibt)');
});

test('unknown stays unknown, never 0', () => {
  const p = parseChannelPlan(null);
  assert.equal(p.avoidable, null);
  assert.deepEqual(p.bands, []);
  assert.equal(bandSummary({ conflicts: null }), '— unbekannt');
});

test('the section has no apply or write action', () => {
  const here = dirname(fileURLToPath(import.meta.url));
  const src = readFileSync(join(here, 'WifiChannelPlan.tsx'), 'utf8') + readFileSync(join(here, 'channelPlanLogic.ts'), 'utf8');
  assert.ok(!/<button/i.test(src));
  assert.ok(!/'(POST|PUT|PATCH|DELETE)'|callService|callWS|fetch\(/.test(src));
  assert.ok(!/Übernehmen|Anwenden/.test(src));
});

test('1.59.13: a row says unverified only where the rows differ', () => {
  const raw = { bands: [{ band: '5g', suggestion: { verified: false, radios: [
    { router: 'a', radio: 'phy1', channel: 36, dfs: false, allowed_known: true },
    { router: 'b', radio: 'phy1', channel: 44, dfs: false, allowed_known: false },
  ] } }] };
  const s = parseChannelPlan(raw).bands[0].suggestion;
  assert.deepEqual(suggestionNotes(s), [PLAN_UNVERIFIED]);
  assert.deepEqual(radioNotes(s.radios[0], s), []);
  assert.deepEqual(radioNotes(s.radios[1], s), [PLAN_UNVERIFIED]);
  // all known and verified: no note at all
  const ok = parseChannelPlan({ bands: [{ band: '5g', suggestion: { verified: true, radios: [
    { router: 'a', radio: 'phy1', channel: 36, dfs: false, allowed_known: true },
  ] } }] }).bands[0].suggestion;
  assert.deepEqual(suggestionNotes(ok), []);
  assert.deepEqual(radioNotes(ok.radios[0], ok), []);
});

test('1.59.13: no single pair is called unavoidable, only a band at its minimum', () => {
  const p = parseChannelPlan(SAMPLE);
  const conflicts = p.findings.filter(f => f.bandAtMinimum !== null);
  assert.equal(conflicts.length, 11);
  assert.ok(p.findings.every(f => !('unavoidable' in f)));
  assert.ok(conflicts.filter(f => f.band === '2.4g').every(f => f.bandAtMinimum === true));
  assert.ok(conflicts.filter(f => f.band === '5g').every(f => f.bandAtMinimum === false));
  assert.equal(conflicts.filter(f => f.inSuggestion === 'resolved').length, 4);
  const b5 = p.bands.find(b => b.band === '5g');
  assert.equal(b5.exact, true);
  assert.equal(b5.resolved.length, 4);
  assert.equal(b5.added.length, 2);
  assert.equal(b5.avoidable, b5.resolved.length - b5.added.length);
  assert.ok(b5.added.every(line => line.includes('gateway phy1')));
});

// Review of PR #161, finding 2: without a proven minimum the panel says so,
// never "52 vermeidbar, 0 unvermeidbar".
const UNPROVEN = {
  conflicts: 52, avoidable: 52, unavoidable: 0,
  bands: [
    { band: '5g', conflicts: 52, minimum: 0, unavoidable: 0, avoidable: 52, exact: false,
      minimum_unknown: 'search_budget', left: 37,
      suggestion: { conflicts: 37, exact: false, radios: [] } },
  ],
};

test('PR #161: an unproven minimum is "nicht berechnet" with what the best suggestion leaves', () => {
  const p = parseChannelPlan(UNPROVEN);
  const b = p.bands[0];
  assert.equal(b.exact, false);
  assert.equal(b.left, 37);
  assert.equal(b.minimumUnknown, 'search_budget');
  assert.equal(bandSummary(b),
    '52 Konflikte: Minimum nicht berechnet (Flotte zu groß für die Suche); der beste gefundene Vorschlag lässt 37 übrig');
  const k = planKpis(p);
  assert.equal(k.avoidable, '—');
  assert.equal(k.unavoidable, '—');
  assert.match(k.avoidableSub, /Minimum nicht berechnet/);
  assert.equal(k.unavoidableSub, 'bester gefundener Vorschlag lässt 37 übrig');
  assert.doesNotMatch(JSON.stringify(k) + bandSummary(b), /0 unvermeidbar|52 vermeidbar/);
});

test('PR #161: 6 GHz without a search says there is no suggestion yet', () => {
  const p = parseChannelPlan({ bands: [{ band: '6g', conflicts: 1, minimum: 0, unavoidable: 0, avoidable: 1,
    exact: false, minimum_unknown: 'no_search', left: 1, suggestion: null }] });
  assert.equal(bandSummary(p.bands[0]),
    '1 Konflikt: Minimum nicht berechnet – für dieses Band gibt es noch keinen Vorschlag');
});

test('PR #161: with proven minima the KPIs are the numbers of the issue', () => {
  const k = planKpis(parseChannelPlan(SAMPLE));
  assert.deepEqual([k.avoidable, k.unavoidable], ['2', '9']);
  assert.equal(k.avoidableSub, 'zählt in der Reparaturmeldung');
  assert.equal(k.unavoidableSub, 'Information, bei heutigen Kanalbreiten');
});
