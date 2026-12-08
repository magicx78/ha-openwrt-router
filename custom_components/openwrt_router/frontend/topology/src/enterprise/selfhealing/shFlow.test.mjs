// The confirmation flow of the Self-Healing tab (node:test), driven with a
// fake ShWriteApi that counts calls: no request without an open dialog, no
// approval without the ticked confirmation, one request per confirmation
// (a double click sends one POST), and the dialog stays shut while busy.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FLOW_INIT, canConfirm, createShFlow, failureText, targetComplete, ticketMatches } from './shFlow.ts';
import { ShApiError } from './shLogic.ts';

const here = dirname(fileURLToPath(import.meta.url));
const R = JSON.parse(readFileSync(join(here, 'shFixtureReleased.json'), 'utf8'));
const W = R.detail_waiting.body.action;
const APPROVE = { kind: 'approve', actionId: W.action_id, bindingHash: W.approval.binding_hash, fingerprint: W.state_fingerprint };
/** The record as the tab holds it now (RecordDetail's fields the ticket is checked against). */
// docs 18.10: with its routers to confirm (none here; shNeighbours.test.mjs has the rest)
const CURRENT = { actionId: W.action_id, state: 'waiting_approval', approvalBindingHash: W.approval.binding_hash, stateFingerprint: W.state_fingerprint, neighboursToConfirm: [] };

function fakeWrite({ fail = null, hold = false } = {}) {
  const calls = [];
  let release;
  const gate = hold ? new Promise(r => { release = r; }) : null;
  const answer = async (name, args) => {
    calls.push([name, ...args]);
    if (gate) await gate;
    if (fail) throw fail;
    return { ok: true, code: name === 'setMode' ? `mode_${args[1]}` : 'ok', actionId: null };
  };
  return {
    calls,
    release: () => release?.(),
    write: {
      setMode: (...a) => answer('setMode', a),
      preflight: (...a) => answer('preflight', a),
      approve: (...a) => answer('approve', a),
      reject: (...a) => answer('reject', a),
      cancel: (...a) => answer('cancel', a),
      escalate: (...a) => answer('escalate', a),
      releaseStuck: (...a) => answer('releaseStuck', a),
      releaseHold: (...a) => answer('releaseHold', a),
      acknowledgeBreaker: (...a) => answer('acknowledgeBreaker', a),
    },
  };
}

function flowWith(fake) {
  const states = [];
  let done = 0;
  const dones = [];
  const flow = createShFlow({ write: fake.write, onChange: s => states.push(s), onDone: (t, r) => { done += 1; dones.push([t, r]); } });
  return { flow, states, done: () => done, dones };
}

test('confirm without an open dialog sends nothing', async () => {
  const fake = fakeWrite();
  const { flow, done } = flowWith(fake);
  await flow.confirm();
  flow.setAck(true); // no dialog: ignored
  assert.equal(flow.state.ack, false);
  await flow.confirm();
  assert.equal(fake.calls.length, 0);
  assert.equal(done(), 0);
  assert.equal(canConfirm(FLOW_INIT), false);
});

test('an approval needs the ticked confirmation; the dialog resets it every time', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  flow.open(APPROVE);
  assert.equal(canConfirm(flow.state, CURRENT), false);
  await flow.confirm(CURRENT);
  assert.equal(fake.calls.length, 0, 'unticked: no POST');
  flow.setAck(true);
  flow.close();
  flow.open(APPROVE);
  assert.equal(flow.state.ack, false, 'a new dialog starts unticked');
  await flow.confirm(CURRENT);
  assert.equal(fake.calls.length, 0);
  flow.setAck(true);
  assert.equal(canConfirm(flow.state, CURRENT), true);
  await flow.confirm(CURRENT);
  assert.deepEqual(fake.calls, [['approve', W.action_id, { bindingHash: APPROVE.bindingHash, fingerprint: APPROVE.fingerprint, savedConfigIsRunning: true, neighboursConfirmed: [] }]]);
  assert.equal(flow.state.dialog, null);
  assert.equal(flow.state.ack, false);
  assert.equal(flow.state.result.ok, true);
});

test('an approval without its ticket cannot be confirmed', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  for (const t of [{ ...APPROVE, bindingHash: null }, { ...APPROVE, fingerprint: '' }, { ...APPROVE, actionId: 'rem_x' }]) {
    flow.open(t);
    flow.setAck(true);
    assert.equal(targetComplete(t), false);
    await flow.confirm();
    flow.close();
  }
  assert.equal(fake.calls.length, 0);
});

test('a double click sends one request; while busy nothing opens, closes or ticks', async () => {
  const fake = fakeWrite({ hold: true });
  const { flow, done } = flowWith(fake);
  flow.open({ kind: 'reject', actionId: W.action_id });
  const first = flow.confirm();
  const second = flow.confirm();
  assert.equal(flow.state.busy, true);
  assert.equal(canConfirm(flow.state), false);
  flow.close();
  flow.open({ kind: 'preflight', actionId: W.action_id });
  assert.equal(flow.state.dialog.kind, 'reject', 'busy: the dialog stays');
  fake.release();
  await Promise.all([first, second]);
  assert.deepEqual(fake.calls, [['reject', W.action_id]]);
  assert.equal(flow.state.busy, false);
  assert.equal(flow.state.dialog, null);
  assert.equal(done(), 1);
});

test('mode and preflight go through the same dialog', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  flow.open({ kind: 'mode', routerId: W.router_id, mode: 'approval' });
  await flow.confirm();
  assert.equal(flow.state.result.text, 'Modus gesetzt: Freigabe.');
  flow.open({ kind: 'preflight', actionId: W.action_id });
  assert.equal(flow.state.result, null, 'a new dialog clears the last result');
  await flow.confirm();
  assert.deepEqual(fake.calls, [['setMode', W.router_id, 'approval'], ['preflight', W.action_id]]);
  // a mode the tab does not offer is not complete
  assert.equal(targetComplete({ kind: 'mode', routerId: W.router_id, mode: 'auto_heal' }), false);
});

test('a refused request closes the dialog, says why in words and reloads', async () => {
  const fake = fakeWrite({ fail: new ShApiError(409, 'refused', { reason: 'binding_changed' }) });
  const { flow, done } = flowWith(fake);
  flow.open(APPROVE);
  flow.setAck(true);
  await flow.confirm(CURRENT);
  assert.equal(flow.state.result.ok, false);
  assert.match(flow.state.result.text, /^Abgelehnt: /);
  assert.doesNotMatch(flow.state.result.text, /binding_changed/);
  assert.equal(done(), 1);
});

test('failure texts never show a server message and never claim success', () => {
  assert.match(failureText(new ShApiError(404, 'unknown_action')), /gibt es nicht \(mehr\)/);
  assert.match(failureText(new ShApiError(400, 'invalid_request', { field: 'acknowledged', reason: 'missing' })), /acknowledged: fehlt/);
  assert.match(failureText(new ShApiError(null, 'timeout')), /unklar/);
  assert.match(failureText(new TypeError('Failed to fetch')), /unklar/);
  assert.match(failureText(new ShApiError(null, 'not_sent', { reason: 'not_acknowledged' })), /^Nicht gesendet/);
});

test('P2-2: an approval is sent only while the record is still the one the dialog shows', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  flow.open(APPROVE);
  flow.setAck(true);
  const other = '1'.repeat(64);
  for (const [why, current] of [
    ['no record', null],
    ['another record', { ...CURRENT, actionId: `rem_${'e'.repeat(32)}` }],
    ['no longer waiting', { ...CURRENT, state: 'approved' }],
    ['cancelled', { ...CURRENT, state: 'cancelled' }],
    ['new ticket', { ...CURRENT, approvalBindingHash: other }],
    ['new preflight', { ...CURRENT, stateFingerprint: other }],
    ['ticket gone', { ...CURRENT, approvalBindingHash: null }],
  ]) {
    assert.equal(ticketMatches(flow.state.dialog, current), false, why);
    assert.equal(canConfirm(flow.state, current), false, why);
    await flow.confirm(current);
    assert.equal(fake.calls.length, 0, why);
    assert.ok(flow.state.dialog, `${why}: the dialog stays open (it says the data changed)`);
  }
  assert.equal(canConfirm(flow.state, CURRENT), true);
  // mode, preflight and reject are not tied to a ticket
  assert.equal(ticketMatches({ kind: 'reject', actionId: W.action_id }, null), true);
});

test('P3-3: the approval sends the real checkbox state, and shWriteApi would refuse anything else', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  flow.open(APPROVE);
  flow.setAck(true);
  await flow.confirm(CURRENT);
  assert.equal(fake.calls[0][2].savedConfigIsRunning, true);
  // the source passes the state through, it does not write a literal true
  const src = readFileSync(join(here, 'shFlow.ts'), 'utf8');
  assert.doesNotMatch(src, /savedConfigIsRunning:\s*true/);
  assert.match(src, /savedConfigIsRunning: ack/);
});

test('P3-8: onDone hands over the target and the answer (a preflight names its new record)', async () => {
  const fake = fakeWrite();
  fake.write.preflight = async id => { fake.calls.push(['preflight', id]); return { ok: true, code: 'preflight_started', actionId: `rem_${'b'.repeat(32)}` }; };
  const { flow, dones } = flowWith(fake);
  flow.open({ kind: 'preflight', actionId: W.action_id });
  await flow.confirm();
  assert.equal(dones.length, 1);
  assert.equal(dones[0][0].kind, 'preflight');
  assert.equal(dones[0][1].actionId, `rem_${'b'.repeat(32)}`);
  // a failure hands over null
  const bad = fakeWrite({ fail: new ShApiError(409, 'refused', { reason: 'x' }) });
  const f2 = flowWith(bad);
  f2.flow.open({ kind: 'reject', actionId: W.action_id });
  await f2.flow.confirm();
  assert.equal(f2.dones[0][1], null);
});

test('C2-H: every admin step goes through the dialog and sends exactly its one request', async () => {
  const fake = fakeWrite();
  const { flow } = flowWith(fake);
  const R0 = W.router_id;
  const targets = [
    [{ kind: 'cancel', actionId: W.action_id }, ['cancel', W.action_id]],
    [{ kind: 'escalate', actionId: W.action_id }, ['escalate', W.action_id]],
    [{ kind: 'release_stuck', actionId: W.action_id }, ['releaseStuck', W.action_id]],
    [{ kind: 'hold_release', routerId: R0 }, ['releaseHold', R0]],
    [{ kind: 'fleet_release' }, ['releaseHold', null]],
    [{ kind: 'breaker_ack', routerId: R0, actionType: 'service.restart', component: 'router:router' }, ['acknowledgeBreaker', R0, 'service.restart', 'router:router']],
  ];
  for (const [t, call] of targets) {
    await flow.confirm();
    assert.equal(fake.calls.length, targets.indexOf(targets.find(x => x[0] === t)), 'nothing without a dialog');
    flow.open(t);
    assert.equal(canConfirm(flow.state), true, t.kind);
    await flow.confirm();
    assert.deepEqual(fake.calls.at(-1), call);
  }
  assert.equal(fake.calls.length, targets.length);
  // an incomplete target can never be confirmed
  for (const bad of [
    { kind: 'hold_release', routerId: 'x' }, { kind: 'breaker_ack', routerId: R0, actionType: 'Service Restart', component: 'router:router' },
    { kind: 'breaker_ack', routerId: R0, actionType: 'service.restart' }, { kind: 'cancel', actionId: 'rem_1' },
  ]) {
    flow.open(bad);
    assert.equal(canConfirm(flow.state), false, JSON.stringify(bad));
    flow.close();
  }
});

test('C2-H: a 429 of the preflight is said in words', () => {
  assert.match(failureText(new ShApiError(429, 'rate_limited', { reason: 'preflight_rate_limited' })), /30 Sekunden/);
  assert.match(failureText(new ShApiError(429, 'rate_limited', {})), /kurz warten/);
});

// ── 1.59.10: a refused step is visible, says why and what to do (run 5: the silent click) ──
import { langOf, noticeInDetail, refusalView } from './shFlow.ts';

const PROPOSED = R.detail_proposed.body.action;
const NETDIAG = R.preflight_refused_netdiag;

test('run 5 replayed: the refused preflight keeps its reason, step and record, and the button is free again', async () => {
  const err = new ShApiError(NETDIAG.status, NETDIAG.body.code, { reason: NETDIAG.body.details.reason });
  const fake = fakeWrite({ fail: err });
  const { flow, done } = flowWith(fake);
  flow.open({ kind: 'preflight', actionId: PROPOSED.action_id });
  await flow.confirm();
  const m = flow.state.result;
  assert.equal(m.ok, false);
  assert.equal(m.reason, 'netdiag_not_measured');
  assert.equal(m.step, 'preflight');
  assert.equal(m.actionId, PROPOSED.action_id);
  assert.equal(flow.state.busy, false, 'the buttons are usable again');
  assert.equal(flow.state.dialog, null);
  assert.equal(done(), 1);
  assert.equal(noticeInDetail(m, PROPOSED.action_id), true);
  assert.equal(noticeInDetail(m, 'rem_other'), false);
  const de = refusalView(m, 'de');
  assert.match(de.title, /Vorabprüfung abgelehnt/);
  assert.match(de.reason, /noch keine aktuelle Messung der Netzwerkdiagnose/);
  assert.match(de.hint, /ein Messintervall nach dem Start/);
  const en = refusalView(m, 'en');
  assert.match(en.title, /Preflight refused/);
  assert.match(en.reason, /no current measurement of network diagnostics/);
  assert.match(en.hint, /one measuring interval after the start/);
  // the notice can be closed; a new dialog clears it as well
  flow.dismiss();
  assert.equal(flow.state.result, null);
  // the same click again: one more request (nothing stays blocked)
  flow.open({ kind: 'preflight', actionId: PROPOSED.action_id });
  await flow.confirm();
  assert.equal(fake.calls.filter(c => c[0] === 'preflight').length, 2);
});

test('every refusal and failure has a visible notice, a success none', () => {
  assert.equal(refusalView({ ok: true, text: 'x', reason: null }), null);
  assert.equal(refusalView(null), null);
  const approve = refusalView({ ok: false, text: 'Abgelehnt: …', reason: 'binding_changed', step: 'approve' }, 'de');
  assert.match(approve.title, /Freigabe abgelehnt/);
  assert.match(approve.hint, /erneut freigeben/);
  // a code without its own hint: the general one; English names the code
  const odd = refusalView({ ok: false, text: 'Abgelehnt: x', reason: 'some_new_code', step: 'approve' }, 'en');
  assert.match(odd.reason, /some_new_code/);
  assert.ok(odd.hint.length > 10);
  // no answer: the outcome is unclear, never "not carried out" (review P2-1)
  const lost = refusalView({ ok: false, text: 'Keine Antwort', reason: 'network', step: 'preflight' }, 'de');
  assert.match(lost.title, /Ergebnis unklar/);
  assert.match(refusalView({ ok: false, text: 'x', reason: 'timeout', step: 'approve' }, 'en').title, /Outcome unclear/);
  assert.match(refusalView({ ok: false, text: 'x', reason: 'not_sent', step: 'approve' }, 'de').title, /nicht ausgeführt/);
});

test('the notice follows the language of Home Assistant (German unless another one is set)', () => {
  assert.equal(langOf('de'), 'de');
  assert.equal(langOf('de-CH'), 'de');
  assert.equal(langOf(undefined), 'de');
  assert.equal(langOf(''), 'de');
  assert.equal(langOf('en'), 'en');
  assert.equal(langOf('en-GB'), 'en');
  assert.equal(langOf('fr'), 'en');
});

test('the approval refused (the silent "Freigeben und ausführen" of the TODO) keeps its step too', async () => {
  const fake = fakeWrite({ fail: new ShApiError(409, 'refused', { reason: 'guard_refused' }) });
  const { flow } = flowWith(fake);
  flow.open(APPROVE);
  flow.setAck(true);
  await flow.confirm(CURRENT);
  assert.equal(flow.state.result.step, 'approve');
  assert.equal(flow.state.result.reason, 'guard_refused');
  assert.equal(noticeInDetail(flow.state.result, W.action_id), true);
});

test('an approval whose record changed is not sent, and the click says so (no silent click)', async () => {
  const fake = fakeWrite();
  const { flow, done } = flowWith(fake);
  flow.open(APPROVE);
  flow.setAck(true);
  // the record ended meanwhile (run of 2026-12-07: cancelled 2.4 s after the preflight)
  await flow.confirm({ ...CURRENT, state: 'cancelled' });
  assert.equal(fake.calls.length, 0, 'nothing sent');
  assert.equal(done(), 0);
  assert.equal(flow.state.result.reason, 'not_sent_changed');
  assert.match(flow.state.result.text, /^Nicht gesendet: der Vorgang hat sich/);
  assert.notEqual(flow.state.dialog, null, 'the dialog stays (it shows that the data changed)');
  const v = refusalView(flow.state.result, 'de');
  assert.match(v.title, /nicht ausgeführt/);
  assert.match(refusalView(flow.state.result, 'en').reason, /^Not sent/);
  // unticked: no message (the box is the reason, the button is disabled)
  flow.close();
  flow.open(APPROVE);
  await flow.confirm({ ...CURRENT, state: 'cancelled' });
  assert.equal(flow.state.result, null);
});
