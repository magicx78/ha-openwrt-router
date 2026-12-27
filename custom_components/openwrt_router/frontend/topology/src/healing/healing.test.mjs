// The words of the Self-Healing choice (docs/self-healing.md, section 19).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  AUTO_REASON, CHOICES, OUTCOME_LINE, dryRunLine, headline, healError, isLocked, lockNote, mayChoose, repairLine, routerOpen,
} from './healModel.ts';
import { mockAutomation } from './healMock.ts';

const here = dirname(fileURLToPath(import.meta.url));
const read = f => readFileSync(join(here, f), 'utf8');
const CODES = JSON.parse(read('../enterprise/selfhealing/shCodes.json'));

test('every reason and answer of the automatic has a German sentence', () => {
  const have = { ...AUTO_REASON, ...OUTCOME_LINE };
  assert.deepEqual(CODES.auto.filter(c => !have[c]), []);
  assert.deepEqual(Object.keys(have).filter(c => !CODES.auto.includes(c)), []);
});

test('as delivered: nothing but watching can be chosen, and the card says so', () => {
  const a = mockAutomation('locked');
  for (const c of CHOICES) assert.equal(isLocked(a, c.id), true, c.id);
  assert.match(lockNote(a), /gesperrt/);
  assert.match(headline(a).sub, /schaut nur zu/);
});

test('the first latch opens "ask", only both open "auto"', () => {
  const ask = mockAutomation('ask');
  assert.deepEqual(CHOICES.map(c => isLocked(ask, c.id)), [false, false, true]);
  assert.match(lockNote(ask), /noch gesperrt/);
  const open = mockAutomation('open');
  assert.deepEqual(CHOICES.map(c => isLocked(open, c.id)), [false, false, false]);
  assert.equal(lockNote(open), null);
});

test('on trial: the card names the released router, the others stay locked', () => {
  const a = mockAutomation('trial');
  assert.deepEqual(CHOICES.map(c => isLocked(a, c.id)), [false, false, false]);
  assert.deepEqual(a.routers.map(r => routerOpen(a, r)), [true, false]);
  assert.match(lockNote(a), /nur für einen überwachten Test: AP Test 1\. Alle anderen/);
  assert.equal(routerOpen(mockAutomation('locked'), {}), false);
  assert.equal(routerOpen(mockAutomation('open'), {}), true);
});

test('only an administrator with a login session may choose', () => {
  const a = mockAutomation('open');
  assert.equal(mayChoose(a), true);
  assert.equal(mayChoose({ ...a, viewer: undefined }), false);
  assert.equal(mayChoose({ ...a, viewer: { admin: true, session: false } }), false);
  assert.equal(mayChoose({ ...a, viewer: { admin: false, session: true } }), false);
  assert.equal(mayChoose({ ...a, status: 'module_disabled' }), false);
});

test('the headline: a repair without proof first, until its router is released', () => {
  const a = mockAutomation('manual');
  assert.equal(headline(a).tone, 'bad');
  const released = { ...a, routers: a.routers.map(r => ({ ...r, held: false })) };
  assert.equal(headline(released).tone, 'ok');
  assert.equal(headline(mockAutomation('off')).tone, 'unknown');
  const auto = mockAutomation('auto');
  assert.match(headline({ ...auto, repairs: auto.repairs.map(r => ({ ...r, state: 'verifying', outcome: null })) }).title, /Reparatur läuft/);
  const waiting = mockAutomation('ask');
  assert.match(headline({ ...waiting, counts: { ...waiting.counts, waiting_approval: 1 } }).title, /wartet auf dein Ja/);
});

test('the dry run in one sentence: what is still open is not counted', () => {
  assert.equal(dryRunLine(undefined), null);
  assert.match(dryRunLine([]), /Bisher gab es keine/);
  const rows = mockAutomation('locked').dry_run;
  assert.equal(dryRunLine(rows), 'Probelauf: Bei 3 Störungen hätte die Automatik 1-mal selbst repariert.');
  assert.match(dryRunLine([rows[1]]), /Bei 1 Störung hätte die Automatik nie/);
  assert.match(dryRunLine([{ ...rows[0], outcome: 'waiting' }]), /Bisher gab es keine/);
});

test('every state has a line, and only a verified repair is good', () => {
  const src = readFileSync(join(here, '../../../../heal_model.py'), 'utf8');
  const states = [...src.split('class ActionState')[1].split('\nclass ')[0].matchAll(/= "([a-z_]+)"/g)].map(m => m[1]);
  assert.equal(states.length, 17);
  for (const state of states) {
    const line = repairLine({ state, automatic: false });
    assert.notEqual(line.text, 'Zustand unbekannt', state);
    assert.equal(line.tone === 'ok', state === 'resolved', state);
  }
});

test('an error never claims a change', () => {
  assert.match(healError({ status: 403, code: 'write_path_not_released' }), /gesperrt.*nichts geändert/);
  assert.match(healError(new Error('x')), /Keine Antwort/);
});

test('"auto" is only sent after the consent; the yes carries the real checkbox', () => {
  const parts = read('HealParts.tsx');
  assert.match(parts, /if \(c\.id === 'auto'\) setConsent\(true\)/);
  assert.match(parts, /disabled=\{!ack \|\| busy\} onClick=\{onYes\}/);
  assert.match(read('HealExpert.tsx'), /if \(c === 'auto'\) setAsking\(r\.router_id\)/);
  assert.match(read('HealCard.tsx'), /onClick=\{\(\) => onYes\(ack, ticked\)\}/);
  assert.match(read('useHeal.ts'), /savedConfigIsRunning: ack/);
});
