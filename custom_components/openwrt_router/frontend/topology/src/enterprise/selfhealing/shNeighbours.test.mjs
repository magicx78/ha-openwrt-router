// The disabled neighbours of a DNS restart (docs 18.10, node:test): the
// detail route names every router entry Home Assistant holds no data of
// (`neighbours_to_confirm`), the approval dialog shows one confirmation per
// router, and the approval sends exactly the confirmed tokens
// (`neighbours_confirmed`). Unreadable list: nothing is approvable.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import * as L from './shLogic.ts';
import * as T from './shTexts.ts';
import { canConfirm, createShFlow, neighboursAcknowledged, ticketOf } from './shFlow.ts';
import { SH_WRITE_BASE, createShWriteApi } from './shWriteApi.ts';

const here = dirname(fileURLToPath(import.meta.url));
const R = JSON.parse(readFileSync(join(here, 'shFixtureReleased.json'), 'utf8'));
const W = R.detail_waiting.body.action;
const HASH = W.approval.binding_hash;
const FP = W.state_fingerprint;
const N1 = `n${'0'.repeat(15)}1`;
const N2 = `n${'a'.repeat(16)}`;
const TWO = [{ token: N1, name: 'AP Garten', reasons: ['dns'] }, { token: N2, name: null, reasons: ['dns'] }];
const APPROVE = { kind: 'approve', actionId: W.action_id, bindingHash: HASH, fingerprint: FP };

function detailWith(neighbours) {
  const b = structuredClone(R.detail_waiting.body);
  if (neighbours === undefined) delete b.neighbours_to_confirm;
  else b.neighbours_to_confirm = neighbours;
  return L.parseDetail(b);
}

// ── (a) the parser ───────────────────────────────────────────────────────

test('the recorded detail answers carry an empty list (nothing to confirm)', () => {
  assert.deepEqual(R.detail_waiting.body.neighbours_to_confirm, []);
  assert.deepEqual(L.parseDetail(R.detail_waiting.body).neighboursToConfirm, []);
});

test('a list of neighbours is read in order, with its names (null: no name to show)', () => {
  assert.deepEqual(detailWith(TWO).neighboursToConfirm, TWO);
  assert.deepEqual(L.parseNeighbours(TWO), TWO);
  // an address or an id is never shown as a name: the router stays, without a name
  assert.deepEqual(L.parseNeighbours([{ token: N1, name: '192.0.2.7' }]), [{ token: N1, name: null, reasons: ['dns'] }]);
});

test('null, a missing key or a broken list is "not readable" (null), never an empty list', () => {
  assert.equal(detailWith(null).neighboursToConfirm, null);
  assert.equal(detailWith(undefined).neighboursToConfirm, null);
  const many = Array.from({ length: 17 }, (_, i) => ({ token: `n${i.toString(16).padStart(16, '0')}`, name: null }));
  for (const [why, bad] of [
    ['not a list', { token: N1, name: null }],
    ['a string', N1],
    ['an entry is no object', [N1]],
    ['token missing', [{ name: 'AP Garten' }]],
    ['token in upper case', [{ token: N1.toUpperCase(), name: null }]],
    ['token too short', [{ token: 'n1234', name: null }]],
    ['token without n', [{ token: '0'.repeat(17), name: null }]],
    ['name not a string', [{ token: N1, name: 7 }]],
    ['name missing', [{ token: N1 }]],
    ['a token twice', [{ token: N1, name: null }, { token: N1, name: 'x' }]],
    ['more than 16', many],
    ['one good, one broken', [TWO[0], { token: 'x', name: null }]],
  ]) {
    assert.equal(L.parseNeighbours(bad), null, why);
    assert.equal(detailWith(bad).neighboursToConfirm, null, why);
  }
  assert.equal(L.parseNeighbours(many.slice(0, 16)).length, 16);
});

test('the reasons of a router are read (docs 18.12): missing is DNS only, a broken list is not readable', () => {
  assert.deepEqual(L.parseNeighbours([{ token: N1, name: 'ap4', reasons: ['placement'] }]),
    [{ token: N1, name: 'ap4', reasons: ['placement'] }]);
  assert.deepEqual(L.parseNeighbours([{ token: N1, name: 'ap6', reasons: ['placement', 'dns'] }]),
    [{ token: N1, name: 'ap6', reasons: ['dns', 'placement'] }], 'sorted');
  assert.deepEqual(L.parseNeighbours([{ token: N1, name: 'x' }]), [{ token: N1, name: 'x', reasons: ['dns'] }]);
  for (const [why, reasons] of [
    ['empty', []], ['unknown code', ['other']], ['twice', ['dns', 'dns']], ['not a list', 'dns'], ['null', null],
  ]) {
    assert.equal(L.parseNeighbours([{ token: N1, name: 'x', reasons }]), null, why);
  }
});

test('a router that might hang behind is confirmed as "hängt nicht hinter diesem Router"', () => {
  const ap4 = { token: N1, name: 'ap4', reasons: ['placement'] };
  assert.equal(L.neighbourAckText(ap4), 'Router „ap4“ hängt nicht hinter diesem Router.');
  const both = { token: N2, name: 'ap6', reasons: ['dns', 'placement'] };
  assert.equal(L.neighbourAckText(both),
    'Router „ap6“ hängt nicht hinter diesem Router, und er ist abgeschaltet oder nutzt die Adresse dieses Routers weder selbst als DNS noch verteilt er sie an seine Geräte.');
  assert.equal(L.neighboursTitle([ap4]), L.PLACEMENT_TITLE);
  assert.equal(L.neighboursTitle(TWO), L.NEIGHBOURS_TITLE);
  assert.equal(L.neighboursTitle([ap4, TWO[0]]), L.NEIGHBOURS_BOTH_TITLE);
  assert.match(L.PLACEMENT_HINT, /Mindestwert/);
});

test('the text of a confirmation names the router, or says it has no name and shows a short token', () => {
  assert.equal(L.neighbourAckText(TWO[0]),
    'Router „AP Garten“ ist abgeschaltet oder nutzt die Adresse dieses Routers weder selbst als DNS noch verteilt er sie an seine Geräte.');
  const unnamed = L.neighbourAckText(TWO[1]);
  assert.match(unnamed, /^Ein Router ohne anzeigbaren Namen \(Kennung naaaaa…\) ist abgeschaltet oder nutzt/);
  assert.ok(!unnamed.includes(N2), 'the token is shortened');
});

// ── (b) the write client ─────────────────────────────────────────────────

function world() {
  const calls = [];
  const hass = { auth: { data: { access_token: 'tok' } } };
  const fetch = async (url, init) => {
    calls.push({ url, body: JSON.parse(init.body) });
    return { ok: true, status: 200, json: async () => ({ ok: true, code: 'approved' }) };
  };
  return { api: createShWriteApi(() => hass, { fetch }), calls };
}

const notSent = reason => err => err instanceof L.ShApiError && err.code === 'not_sent' && err.details.reason === reason;

test('the approval sends the confirmed tokens; without any it sends the body as before', async () => {
  const w = world();
  await w.api.approve(W.action_id, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true, neighboursConfirmed: [N1, N2] });
  await w.api.approve(W.action_id, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true, neighboursConfirmed: [] });
  await w.api.approve(W.action_id, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true });
  const base = { binding_hash: HASH, preflight_fingerprint: FP, acknowledged: ['saved_config_is_running'] };
  assert.deepEqual(w.calls.map(c => [c.url.slice(SH_WRITE_BASE.length + 1), c.body]), [
    [`actions/${W.action_id}/approve`, { ...base, neighbours_confirmed: [N1, N2] }],
    [`actions/${W.action_id}/approve`, base],
    [`actions/${W.action_id}/approve`, base],
  ]);
});

test('invalid tokens never leave the browser', async () => {
  const w = world();
  const many = Array.from({ length: 17 }, (_, i) => `n${i.toString(16).padStart(16, '0')}`);
  for (const bad of [[N1, N1], ['x'], [N1.toUpperCase()], [`${N1}0`], [7], [null], many, N1, { 0: N1 }, null]) {
    await assert.rejects(
      w.api.approve(W.action_id, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true, neighboursConfirmed: bad }),
      notSent('invalid_neighbours'), JSON.stringify(bad),
    );
  }
  // the saved-config confirmation is still checked first
  await assert.rejects(w.api.approve(W.action_id, { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: false, neighboursConfirmed: [N1] }),
    notSent('not_acknowledged'));
  assert.equal(w.calls.length, 0);
});

// ── (c) the flow: the button only with every box ticked ──────────────────

function fakeWrite() {
  const calls = [];
  const answer = name => async (...a) => { calls.push([name, ...a]); return { ok: true, code: 'approved', actionId: null }; };
  return {
    calls,
    write: {
      setMode: answer('setMode'), preflight: answer('preflight'), approve: answer('approve'), reject: answer('reject'),
      cancel: answer('cancel'), escalate: answer('escalate'), releaseStuck: answer('releaseStuck'),
      releaseHold: answer('releaseHold'), acknowledgeBreaker: answer('acknowledgeBreaker'),
    },
  };
}

test('the record of the dialog carries the neighbour list of its detail answer', () => {
  const d = detailWith(TWO);
  const t = ticketOf(d);
  assert.equal(t.actionId, W.action_id);
  assert.equal(t.approvalBindingHash, HASH);
  assert.equal(t.stateFingerprint, FP);
  assert.deepEqual(t.neighboursToConfirm, TWO);
  assert.equal(ticketOf(null), null);
});

test('the approval is confirmable only with the saved-config box AND every router box ticked', async () => {
  const fake = fakeWrite();
  const flow = createShFlow({ write: fake.write, onChange: () => {} });
  const current = ticketOf(detailWith(TWO));
  flow.open(APPROVE);
  flow.setAck(true);
  assert.equal(canConfirm(flow.state, current), false, 'no router ticked');
  flow.setNeighbourAck(N1, true, TWO);
  assert.equal(canConfirm(flow.state, current), false, 'one of two');
  await flow.confirm(current);
  assert.equal(fake.calls.length, 0);
  flow.setNeighbourAck(N2, true, TWO);
  assert.equal(neighboursAcknowledged(flow.state, TWO), true);
  assert.equal(canConfirm(flow.state, current), true);
  flow.setAck(false);
  assert.equal(canConfirm(flow.state, current), false, 'routers ticked, saved config not');
  flow.setAck(true);
  flow.setNeighbourAck(N1, false, TWO);
  assert.equal(canConfirm(flow.state, current), false, 'unticked again');
  flow.setNeighbourAck(N1, true, TWO);
  // a token that is not in the list is ignored
  flow.setNeighbourAck(`n${'b'.repeat(16)}`, true, TWO);
  await flow.confirm(current);
  assert.deepEqual(fake.calls, [['approve', W.action_id,
    { bindingHash: HASH, fingerprint: FP, savedConfigIsRunning: true, neighboursConfirmed: [N1, N2] }]]);
  assert.deepEqual(flow.state.neighbourAcks, [], 'the dialog closed: reset');
});

test('no routers: as before; an unreadable list: never confirmable', async () => {
  const fake = fakeWrite();
  const flow = createShFlow({ write: fake.write, onChange: () => {} });
  flow.open(APPROVE);
  flow.setAck(true);
  assert.equal(canConfirm(flow.state, ticketOf(detailWith(null))), false, 'null');
  assert.equal(canConfirm(flow.state, ticketOf(detailWith([{ token: 'x', name: null }]))), false, 'broken');
  assert.equal(canConfirm(flow.state, { ...ticketOf(detailWith([])), neighboursToConfirm: undefined }), false, 'not given');
  const none = ticketOf(detailWith([]));
  assert.equal(canConfirm(flow.state, none), true);
  await flow.confirm(none);
  assert.deepEqual(fake.calls[0][2].neighboursConfirmed, []);
  // other dialogs do not care about neighbours
  flow.open({ kind: 'reject', actionId: W.action_id });
  assert.equal(canConfirm(flow.state, null), true);
});

test('a new list (reloaded) resets the router boxes; a new dialog starts unticked', () => {
  const flow = createShFlow({ write: fakeWrite().write, onChange: () => {} });
  flow.open(APPROVE);
  flow.setAck(true);
  flow.setNeighbourAck(N1, true, TWO);
  flow.setNeighbourAck(N2, true, TWO);
  assert.equal(neighboursAcknowledged(flow.state, TWO), true);
  // the list came back with one router more
  const THREE = [...TWO, { token: `n${'c'.repeat(16)}`, name: 'AP Keller' }];
  assert.equal(neighboursAcknowledged(flow.state, THREE), false);
  assert.equal(canConfirm(flow.state, ticketOf(detailWith(THREE))), false);
  // ticking in the new list starts from nothing: the old ticks are gone
  flow.setNeighbourAck(N1, true, THREE);
  assert.deepEqual(flow.state.neighbourAcks, [N1]);
  assert.equal(neighboursAcknowledged(flow.state, THREE), false);
  // and the old list does not come back to life
  assert.equal(neighboursAcknowledged(flow.state, TWO), false);
  flow.close();
  flow.open(APPROVE);
  assert.deepEqual(flow.state.neighbourAcks, []);
  assert.equal(flow.state.neighbourKey, null);
  // without a dialog, or in another dialog, nothing is ticked
  flow.close();
  flow.setNeighbourAck(N1, true, TWO);
  assert.deepEqual(flow.state.neighbourAcks, []);
  flow.open({ kind: 'reject', actionId: W.action_id });
  flow.setNeighbourAck(N1, true, TWO);
  assert.deepEqual(flow.state.neighbourAcks, []);
});

test('the flow passes the real ticks through (no literal list)', () => {
  const src = readFileSync(join(here, 'shFlow.ts'), 'utf8');
  assert.match(src, /const neighbours = ackedNeighbours\(state, current\?\.neighboursToConfirm\);/);
  assert.match(src, /neighboursConfirmed: neighbours,/);
});

// ── (d) the texts of the new codes ───────────────────────────────────────

test('the new codes have their German texts', () => {
  assert.equal(L.routeText('neighbours_not_acknowledged'),
    'Freigabe abgelehnt: nicht jeder zu bestätigende Router ist bestätigt, oder die Liste hat sich geändert.');
  assert.equal(L.routeText('neighbours_unknown'),
    'Freigabe abgelehnt: welche Router zu bestätigen sind, ist gerade nicht lesbar.');
  // as a reason of a preflight check it is no refusal
  assert.doesNotMatch(L.reasonText('neighbours_unknown'), /abgelehnt/i);
  assert.match(L.reasonText('neighbours_unknown'), /ohne Daten in Home Assistant oder mit unsicherer Lage/);
  assert.match(L.reasonText('placement_unknown'), /hinter diesem Router/);
  assert.match(L.reasonText('dependants_lower_bound'), /Mindestwert/);
  assert.equal(L.reasonText('approved_neighbours_acknowledged'),
    'Freigegeben; der Admin hat bestätigt, dass die gespeicherte Konfiguration die laufende ist, und jeden aufgeführten Router einzeln bestätigt.');
  assert.equal(L.reasonText('service_neighbours_unconfirmed'),
    'Router ohne aktuelle Daten in Home Assistant (abgeschaltet, nicht geladen oder seit 30 Minuten nicht erreichbar) – vor der Freigabe einzeln bestätigen');
  assert.equal(T.IMPACT_TEXT.service_neighbours_unconfirmed, 'Router ohne aktuelle Daten, einzeln zu bestätigen');
  // review P1-2/P2-1 of the fix: the unreachable routers and the stop before the call
  assert.match(L.NEIGHBOURS_HINT, /30 Minuten nicht erreichbar/);
  assert.equal(L.reasonText('neighbours_changed'),
    'Abgebrochen: die zu bestätigenden Router sind nicht mehr genau die, die der Admin bestätigt hat (oder nicht lesbar). Kein Router-Aufruf.');
  assert.equal(L.reasonText('call_not_sent_neighbours_changed'),
    'Nicht gesendet: die zu bestätigenden Router haben sich seit der Freigabe geändert.');
  // second review P2-2: a neighbour that blocks at the gate
  assert.equal(L.reasonText('call_not_sent_neighbour_blocks'),
    'Nicht gesendet: ein anderer Router hängt jetzt belegt am DNS dieses Routers oder sein Zustand ist nicht lesbar.');
  assert.ok(T.FACT_TEXT.service_neighbours_unconfirmed, 'the fact name');
  assert.match(L.NEIGHBOURS_UNKNOWN_TEXT, /nicht lesbar/);
  // a 409 of the approval says it in words, never the code
  const t = L.routeText('neighbours_not_acknowledged');
  assert.doesNotMatch(t, /neighbours/);
});
