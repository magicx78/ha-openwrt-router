// Tests of the Kanalplan logic (node:test). The sample is the backend's
// answer for the fleet of tests/channel_plan_fleet_case.py (made-up MACs,
// no address, no SSID): 11 conflicts, 2 avoidable, 9 unavoidable.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  PLAN_DFS, PLAN_UNVERIFIED, bandSummary, moveText, parseChannelPlan, radioNotes, suggestionSummary,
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
  assert.equal(suggestionSummary(b5.suggestion, 'Vorschlag'), 'Vorschlag: 5 Konflikte bleiben');
  assert.equal(b5.widthVariant.widthMhz, 80);
  assert.equal(b5.widthVariant.conflicts, 2);
});

test('DFS is never shown as safe and unknown allowed channels are unverified', () => {
  const p = parseChannelPlan(SAMPLE);
  for (const b of p.bands) {
    for (const s of [b.suggestion, b.widthVariant].filter(Boolean)) {
      assert.equal(s.verified, false);
      for (const r of s.radios) {
        const notes = radioNotes(r);
        assert.ok(notes.includes(PLAN_UNVERIFIED));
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
