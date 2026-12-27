// Render tests of the Self-Healing tab with an OPEN delivery latch (C2-G,
// node:test). The answers are real route answers from shFixtureReleased.json
// (tests/test_sh_panel_fixture_released_c2g.py: a waiting approval, a MANUAL
// record, an open breaker, a held router and a paused fleet). Rendered with
// react-dom/server like shRender.test.mjs, into its own bundle file.
//
// The rule under test: a control that changes something appears only with
// an open latch AND an administrator (Home Assistant's user and the server's
// viewer) with a login session AND a write client; every changing button
// only opens the confirmation dialog, whose confirm button stays disabled
// without the ticked confirmation of an approval.
process.env.TZ = 'Europe/Berlin';

import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '../../..');
const outFile = join(root, 'node_modules/.cache/sh-released-test/bundle.mjs');
const R = JSON.parse(readFileSync(join(here, 'shFixtureReleased.json'), 'utf8'));
const F = JSON.parse(readFileSync(join(here, 'shFixture.json'), 'utf8'));

const inlineCss = {
  name: 'inline-css',
  setup(b) {
    b.onResolve({ filter: /\.css\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')), namespace: 'css-inline' }));
    b.onLoad({ filter: /.*/, namespace: 'css-inline' }, a => ({ contents: readFileSync(a.path, 'utf8'), loader: 'text' }));
  },
};

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export * from './shLogic.ts';",
        "export { DIALOG_CHANGED_TEXT, MANUAL_UNKNOWN_TEXT, SelfHealingScreen, SH_INIT, dialogKey } from './SelfHealingView';",
        "export { FLOW_INIT, mustCloseDialog } from './shFlow.ts';",
        "export { MOCK_APPROVAL_VALID_S, createMockShApi, createMockShWriteApi, releasedOverview, shiftReleased } from './shMock.ts';",
        "export { STOPPED_TITLE, STUCK_HINT, VERIFYING_HINT, VERIFYING_NO_BEFORE, VERIFYING_NO_WINDOW } from './SelfHealingView';",
      ].join('\n'),
      resolveDir: here,
      loader: 'ts',
    },
    bundle: true,
    format: 'esm',
    platform: 'node',
    jsx: 'automatic',
    outfile: outFile,
    external: ['react', 'react-dom', 'react/jsx-runtime', 'react-dom/client', 'react-dom/server'],
    define: { 'import.meta.env.DEV': 'false' },
    plugins: [inlineCss],
    logLevel: 'silent',
  });
  M = await import(pathToFileURL(outFile).href);
});

const h = React.createElement;
const noop = () => {};
const WAITING = R.detail_waiting.body.action;
const MANUAL = R.detail_manual.body.action;

/** A plan of the selected record whose blocked_by is ``blockedBy`` (null: no plan loaded). */
function planOf(selected, blockedBy) {
  if (blockedBy === null) return null;
  return M.parsePlans({ plans: [{ action_id: selected, state: 'waiting_approval', blockers: blockedBy, blocked_by: blockedBy }] })[0];
}

function state({ src = R, overview = 'overview', mutate = null, detail = null, selected = null, blockedBy = [] } = {}) {
  const s = { ...M.SH_INIT };
  const ovBody = structuredClone(src[overview].body);
  if (mutate) mutate(ovBody);
  s.overview = M.parseOverview(ovBody);
  s.list = M.parseActions(src === R ? R.actions.body : F.actions.body);
  s.settings = M.parseSettings(src.settings.body);
  if (detail) {
    s.detail = M.parseDetail(R[detail].body);
    s.plan = planOf(selected, blockedBy);
    s.planFor = selected;
  }
  return s;
}

function controls(flow = {}) {
  const opened = [];
  return {
    opened,
    c: {
      flow: { ...M.FLOW_INIT, ...flow },
      onOpen: t => opened.push(t),
      onClose: noop,
      onAck: noop,
      onConfirm: noop,
    },
  };
}

function screen(s, { isAdmin = true, ctl = controls().c, selected = null, filters = M.DEFAULT_LIST_FILTERS } = {}) {
  return renderToStaticMarkup(h(M.SelfHealingScreen, {
    state: s, isAdmin, controls: ctl, filters, selected, onRefresh: noop, onFilters: noop, onSelect: noop,
  }));
}

const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', '#x27': "'", '#39': "'", nbsp: ' ' };
function text(html) {
  return html.replace(/<style>[\s\S]*?<\/style>/g, '').replace(/<[^>]+>/g, ' ')
    .replace(/&(amp|lt|gt|quot|#x27|#39|nbsp);/g, (_, e) => ENT[e]).replace(/\s+/g, ' ').trim();
}
const body = html => html.replace(/<style>[\s\S]*?<\/style>/g, '');
const buttons = html => [...body(html).matchAll(/<button([^>]*)>([\s\S]*?)<\/button>/g)].map(m => ({ attrs: m[1], label: text(m[2]) }));
const CHANGING = /^(Beobachten|Freigabe|Freigeben …|Ablehnen …|Vorabprüfung starten …|Modus setzen|Prüfung starten|Freigeben und ausführen|Ablehnen|Wird gesendet …|Abbrechen)$/;
const changing = html => buttons(html).filter(b => CHANGING.test(b.label)).map(b => b.label);

/** C2-H: the released overview without hold, pause and breaker (nothing stops the approval). */
const CLEAR = b => Object.assign(b, M.releasedOverview({ status: 200, body: structuredClone(b) }, 'clear').body);

const waitingDetail = (opts = {}) => {
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR });
  return screen(s, { selected: WAITING.action_id, ...opts });
};
const manualDetail = (opts = {}) => {
  const s = state({ detail: 'detail_manual', selected: MANUAL.action_id });
  return screen(s, { selected: MANUAL.action_id, ...opts });
};

test('the fixture is what the tests need: open latch, admin with a session, waiting and MANUAL records', () => {
  const ov = M.parseOverview(R.overview.body);
  assert.equal(M.isReleased(ov), true);
  assert.deepEqual(ov.viewer, { admin: true, session: true });
  assert.equal(WAITING.state, 'waiting_approval');
  assert.equal(MANUAL.state, 'manual_recovery_required');
  assert.equal(M.controlsAllowed(ov, true, true), true);
  assert.equal(M.controlsAllowed(ov, false, true), false);
  assert.equal(M.controlsAllowed(ov, true, false), false);
});

test('released, admin with a session: mode buttons per router and the approval buttons', () => {
  const html = waitingDetail();
  const labels = changing(html);
  assert.ok(labels.includes('Beobachten') && labels.includes('Freigabe'), labels.join(','));
  assert.ok(labels.includes('Freigeben …') && labels.includes('Ablehnen …'), labels.join(','));
  const t = text(html);
  assert.ok(!t.includes(M.OBSERVE_TITLE), 'the latch notice is not shown when open');
  assert.ok(t.includes('AP Wohnzimmer'), 'the router name, not its id');
  // the current mode is pressed and disabled (nothing to change)
  const approval = buttons(html).find(b => b.label === 'Freigabe');
  assert.match(approval.attrs, /aria-pressed="true"/);
  assert.match(approval.attrs, /disabled/);
});

test('a router name that only carries an id is not shown as a name (short label instead)', () => {
  const rid = WAITING.router_id;
  for (const bad of [`Router ${rid}`, rid.slice(0, 12), 'Router 01JABCDEFGHJKMNPQRSTVWXYZ0', `rem_${'a'.repeat(32)}`]) {
    const s = state({ mutate: b => { b.routers[0].name = bad; } });
    const t = text(screen(s));
    assert.ok(!t.includes(bad), bad);
    assert.ok(t.includes(M.routerText(rid)), `${bad}: falls back to ${M.routerText(rid)}`);
  }
  assert.equal(M.nameOf('AP Wohnzimmer', rid), 'AP Wohnzimmer');
  assert.equal(M.nameOf('Keller 2', rid), 'Keller 2');
});

test('latch closed: no control at all, and the notice says why', () => {
  for (const mutate of [
    b => { b.write_path_released = false; b.write_path = false; b.release_mode = 'observe_only'; },
    b => { b.write_path_released = false; },
    b => { delete b.write_path_released; },
    b => { b.write_path = false; },
  ]) {
    const s = state({ mutate, detail: 'detail_waiting', selected: WAITING.action_id });
    const html = screen(s, { selected: WAITING.action_id });
    assert.deepEqual(changing(html), []);
    assert.doesNotMatch(body(html), /<input\b|role="dialog"/);
  }
  // the shipped fixture (latch shut) shows the notice word for word
  const t = text(screen(state({ src: F })));
  assert.ok(t.includes('Reparaturen sind in dieser Version noch nicht freigeschaltet; Self-Healing beobachtet nur.'), t.slice(0, 300));
  assert.deepEqual(changing(screen(state({ src: F }))), []);
});

test('a non-admin never sees a control (by Home Assistant, by the server or without a session)', () => {
  // Home Assistant says: no admin
  assert.deepEqual(changing(waitingDetail({ isAdmin: false })), []);
  // the server says: no admin, or no login session (long-lived token)
  for (const viewer of [{ admin: false, session: true }, { admin: true, session: false }, undefined]) {
    const s = state({ mutate: b => { if (viewer) b.viewer = viewer; else delete b.viewer; }, detail: 'detail_waiting', selected: WAITING.action_id });
    assert.deepEqual(changing(screen(s, { selected: WAITING.action_id })), [], JSON.stringify(viewer));
  }
  // the real non-admin answer
  const user = screen(state({ overview: 'user_overview' }), { isAdmin: false });
  assert.deepEqual(changing(user), []);
  assert.ok(!text(user).includes('AP Wohnzimmer'), 'no names for non-admins');
  // without a write client (controls null) nothing either
  assert.deepEqual(changing(screen(state({ detail: 'detail_waiting', selected: WAITING.action_id }), { ctl: null, selected: WAITING.action_id })), []);
});

test('the waiting approval names router, action, reason, preflight, backup, what happens and no rollback', () => {
  const t = text(waitingDetail());
  assert.ok(t.includes('AP Wohnzimmer'));
  assert.ok(t.includes(M.NO_ROLLBACK_TEXT), 'no rollback is said');
  assert.ok(t.includes(M.whatHappensText(WAITING.action_type, WAITING.params ?? {}).slice(0, 40)), 'what happens');
  assert.match(t, /Sicherung|Backup/);
  assert.match(t, /Vorabprüfung/);
  // every preflight check is a mark AND a word
  const html = body(waitingDetail());
  const marks = [...html.matchAll(/class="sh-check__mark sh-check__mark--(\w+)"[^>]*>([^<]*)</g)];
  assert.ok(marks.length >= 5, `${marks.length} checks`);
  for (const [, tone, mark] of marks) assert.ok(['✓', '✗', '–', '?'].includes(mark), `${tone} ${mark}`);
});

test('approve opens the dialog; without the ticked confirmation the confirm button is disabled', () => {
  const ticket = { kind: 'approve', actionId: WAITING.action_id, bindingHash: WAITING.approval.binding_hash, fingerprint: WAITING.state_fingerprint };
  const unticked = waitingDetail({ ctl: controls({ dialog: ticket, ack: false }).c });
  const b = body(unticked);
  assert.match(b, /role="dialog"/);
  assert.match(b, /aria-modal="true"/);
  assert.match(b, /aria-labelledby="sh-dialog-title"/);
  assert.match(b, /<input type="checkbox"/);
  assert.ok(text(unticked).includes(M.ACK_LABEL));
  assert.equal(M.ACK_LABEL, 'Die gespeicherte Konfiguration ist die laufende');
  const confirm = buttons(unticked).find(x => x.label === 'Freigeben und ausführen');
  assert.ok(confirm, 'the confirm button');
  assert.match(confirm.attrs, /disabled=""/);
  // ticked: enabled
  const ticked = waitingDetail({ ctl: controls({ dialog: ticket, ack: true }).c });
  assert.doesNotMatch(buttons(ticked).find(x => x.label === 'Freigeben und ausführen').attrs, /disabled/);
  // busy: the confirm button says so and every changing button is disabled
  const busy = waitingDetail({ ctl: controls({ dialog: ticket, ack: true, busy: true }).c });
  const sending = buttons(busy).find(x => x.label === 'Wird gesendet …');
  assert.match(sending.attrs, /disabled=""/);
  assert.match(sending.attrs, /aria-busy="true"/);
  for (const x of buttons(busy).filter(y => CHANGING.test(y.label))) assert.match(x.attrs, /disabled/, x.label);
});

test('the dialog of a reject or a mode change has no checkbox, and is confirmable', () => {
  const rej = waitingDetail({ ctl: controls({ dialog: { kind: 'reject', actionId: WAITING.action_id } }).c });
  assert.doesNotMatch(body(rej), /<input\b/);
  assert.doesNotMatch(buttons(rej).find(x => x.label === 'Ablehnen').attrs, /disabled/);
  const mode = screen(state(), { ctl: controls({ dialog: { kind: 'mode', routerId: WAITING.router_id, mode: 'observe' } }).c });
  assert.match(body(mode), /role="dialog"/);
  assert.ok(buttons(mode).some(x => x.label === 'Modus setzen'));
});

test('MANUAL_RECOVERY_REQUIRED is unmistakable: an alert with a sign and words, in the overview and the detail', () => {
  const html = body(manualDetail());
  assert.match(html, /role="alert"/);
  const t = text(html);
  assert.ok(t.includes(M.MANUAL_TITLE), t.slice(0, 400));
  assert.ok(t.includes('⚠'));
  assert.ok(t.includes(M.stateText('manual_recovery_required')));
  // the closed latch shows it too
  const shut = state({ mutate: b => { b.write_path_released = false; b.write_path = false; } });
  assert.ok(text(screen(shut)).includes(M.MANUAL_TITLE));
});

test('escalation: open breaker, held router and paused fleet are listed in words', () => {
  const t = text(screen(state()));
  assert.ok(t.includes(M.escalationText('breaker_open')), 'breaker');
  assert.ok(t.includes(M.escalationText('router_held')), 'hold');
  assert.match(t, /Flotte/);
  assert.ok(t.includes(M.reasonText('fleet_failures')));
});

test('unknown is never green in the rendered tab', () => {
  // a check whose status is unknown gets the warn mark "?", never the ok tone
  const d = structuredClone(R.detail_waiting.body);
  const checks = d.action.preflight;
  assert.ok(Array.isArray(checks) && checks.length > 0);
  assert.ok(body(waitingDetail()).includes('sh-check__mark--ok'), 'the passed checks are green as they come');
  for (const [i, c] of checks.entries()) c.outcome = ['unknown', 'zz_new', null][i % 3];
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id });
  s.detail = M.parseDetail(d);
  const html = body(screen(s, { selected: WAITING.action_id }));
  assert.doesNotMatch(html, /sh-check__mark--ok|sh-tone--ok/);
  assert.match(html, /sh-check__mark--warn/);
});

test('the result of a change is read out (aria-live) and never only a colour', () => {
  const html = body(screen(state(), { ctl: controls({ result: { ok: false, text: 'Abgelehnt: Die Lage hat sich geändert.' } }).c }));
  assert.match(html, /class="sh-live"[^>]*aria-live="polite"|aria-live="polite"[^>]*class="sh-live"/);
  assert.ok(text(html).includes('Abgelehnt: Die Lage hat sich geändert.'));
});

test('dev mock: the released answers are moved to now, the approval stays valid ten minutes; the fixture is untouched', async () => {
  const before = JSON.stringify(R);
  const now = 2_000_000_000;
  const moved = M.shiftReleased(R.detail_waiting, now).body.action;
  assert.equal(moved.approval.expires_at, now + M.MOCK_APPROVAL_VALID_S);
  assert.equal(M.MOCK_APPROVAL_VALID_S, 600);
  assert.ok(moved.created_at <= now - 60 && moved.created_at > now - 7 * 86400, String(moved.created_at));
  assert.ok(moved.history.every(h => h.ts <= now - 60), 'history in the past');
  assert.equal(M.shiftReleased(R.overview, now).body.generated_at, now);
  // ids, hashes and states stay as recorded
  assert.equal(moved.action_id, WAITING.action_id);
  assert.equal(moved.approval.binding_hash, WAITING.approval.binding_hash);
  assert.equal(JSON.stringify(R), before);
  // the mock api answers with the moved times (real clock)
  const d = await M.createMockShApi('released').action(WAITING.action_id);
  assert.ok(d.action.approvalExpiresAt > Date.now() / 1000 + 500);
});

// ── Review of C2-G (P2-2, P3-4/5/7/12) ──

const TICKET = { kind: 'approve', actionId: WAITING.action_id, bindingHash: WAITING.approval.binding_hash, fingerprint: WAITING.state_fingerprint };
const confirmOf = html => buttons(html).find(x => x.label === 'Freigeben und ausführen');

test('P2-2: the record changed while the dialog is open: the dialog says so and cannot be confirmed', () => {
  const other = '1'.repeat(64);
  const variants = [
    ['new ticket', d => { d.action.approval.binding_hash = other; }],
    ['new preflight', d => { d.action.state_fingerprint = other; }],
    ['no longer waiting', d => { d.action.state = 'approved'; }],
  ];
  for (const [why, change] of variants) {
    const d = structuredClone(R.detail_waiting.body);
    change(d);
    const s = state({ detail: 'detail_waiting', selected: WAITING.action_id });
    s.detail = M.parseDetail(d);
    const html = screen(s, { selected: WAITING.action_id, ctl: controls({ dialog: TICKET, ack: true }).c });
    assert.ok(text(html).includes(M.DIALOG_CHANGED_TEXT), why);
    assert.match(body(html), /data-changed=""/, why);
    assert.match(confirmOf(html).attrs, /disabled=""/, why);
  }
  // the record is gone (another one selected): changed too
  const gone = state({ detail: 'detail_manual', selected: MANUAL.action_id });
  const html = screen(gone, { selected: MANUAL.action_id, ctl: controls({ dialog: TICKET, ack: true }).c });
  assert.ok(text(html).includes(M.DIALOG_CHANGED_TEXT));
  assert.match(confirmOf(html).attrs, /disabled=""/);
  // unchanged: no notice, confirmable
  const same = waitingDetail({ ctl: controls({ dialog: TICKET, ack: true }).c });
  assert.ok(!text(same).includes(M.DIALOG_CHANGED_TEXT));
  assert.doesNotMatch(confirmOf(same).attrs, /disabled/);
});

test('P3-4: the first focus of the dialog is "Abbrechen", never the confirm button', () => {
  const tsx = readFileSync(join(here, 'SelfHealingView.tsx'), 'utf8');
  assert.match(tsx, /\(cancel\.current \?\? el\)\?\.focus\(\);/);
  assert.match(tsx, /<button type="button" ref=\{cancel\}[^\n]*\n\s*Abbrechen\n/);
  assert.doesNotMatch(tsx, /autoFocus/);
});

test('P3-12: dialog keys: Esc closes (not while sending), Tab and Shift+Tab wrap, from outside Tab goes in', () => {
  assert.deepEqual(M.dialogKey('Escape', false, 3, 1, false), { kind: 'close' });
  assert.deepEqual(M.dialogKey('Escape', false, 3, 1, true), { kind: 'block' });
  assert.deepEqual(M.dialogKey('Tab', false, 3, 2, false), { kind: 'focus', index: 0 });
  assert.deepEqual(M.dialogKey('Tab', true, 3, 0, false), { kind: 'focus', index: 2 });
  assert.equal(M.dialogKey('Tab', false, 3, 0, false), null, 'inside: the browser moves on');
  assert.equal(M.dialogKey('Tab', true, 3, 2, false), null);
  assert.deepEqual(M.dialogKey('Tab', false, 3, -1, false), { kind: 'focus', index: 0 });
  assert.deepEqual(M.dialogKey('Tab', true, 3, -1, false), { kind: 'focus', index: 2 });
  assert.deepEqual(M.dialogKey('Tab', false, 0, -1, false), { kind: 'block' });
  assert.equal(M.dialogKey('Enter', false, 3, 0, false), null);
  // the listener uses it, and the focus goes back to the opener on close
  const tsx = readFileSync(join(here, 'SelfHealingView.tsx'), 'utf8');
  assert.match(tsx, /const act = dialogKey\(e\.key, e\.shiftKey,/);
  assert.match(tsx, /if \(opener && opener\.isConnected\) opener\.focus\(\);/);
});

test('P3-5: when the rights go away, an open dialog closes', () => {
  const open = { ...M.FLOW_INIT, dialog: TICKET };
  assert.equal(M.mustCloseDialog(open, false), true);
  assert.equal(M.mustCloseDialog(open, true), false);
  assert.equal(M.mustCloseDialog(M.FLOW_INIT, false), false);
  // and the screen never shows a dialog without the rights
  const shut = state({ mutate: b => { b.write_path_released = false; }, detail: 'detail_waiting', selected: WAITING.action_id });
  assert.doesNotMatch(body(screen(shut, { selected: WAITING.action_id, ctl: controls({ dialog: TICKET, ack: true }).c })), /role="dialog"/);
});

test('P3-7: an unknown MANUAL count is not silent', () => {
  const s = state({ mutate: b => { delete b.counts.by_state.manual_recovery_required; } });
  const html = body(screen(s));
  assert.match(html, /data-manual="unknown"/);
  const t = text(html);
  assert.ok(t.includes(`${M.MANUAL_TITLE}: Anzahl unbekannt`));
  assert.ok(t.includes(M.MANUAL_UNKNOWN_TEXT));
  // zero: nothing
  const zero = state({ mutate: b => { b.counts.by_state.manual_recovery_required = 0; } });
  assert.doesNotMatch(body(screen(zero)), /data-manual=/);
});

// ── C2-H: admin steps and the approval blocked anyway ─────────────────────

const ADMIN_STEPS = ['Schutzschalter bestätigen …', 'Sperre aufheben …', 'Sperre der Flotte aufheben …',
  'Vorgang abbrechen …', 'An Handbearbeitung übergeben …', 'Hängenden Vorgang beenden …'];
const steps = html => buttons(html).map(b => b.label).filter(l => ADMIN_STEPS.includes(l));
const FLEET_HOLD = b => Object.assign(b, M.releasedOverview({ status: 200, body: structuredClone(b) }, 'fleet_hold').body);

test('C2-H: an approval that would be stopped anyway has no approve button, and says why in words', () => {
  // the recorded overview: the record's router is held, the fleet paused, the action's breaker open
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id });
  const html = screen(s, { selected: WAITING.action_id });
  const labels = buttons(html).map(b => b.label);
  assert.ok(!labels.includes('Freigeben …'), labels.join(','));
  assert.ok(labels.includes('Ablehnen …'), 'reject stays possible');
  const t = text(html);
  assert.ok(t.includes(M.STOPPED_TITLE));
  for (const c of ['router_held', 'fleet_paused', 'breaker_open']) assert.ok(t.includes(M.reasonText(c)), c);
  assert.match(body(html), /data-stoppers="[^"]*router_held/);
  // the plan's blocked_by counts too, even when the overview knows nothing
  assert.deepEqual(M.executionStoppers({ blockedBy: ['cooling_down'] }, { routerId: null, actionType: null }, null), ['cooling_down']);
  // review of C2-H, P3-3: without the plan nothing is known, so no approval
  assert.deepEqual(M.executionStoppers(null, { routerId: null, actionType: null }, null), ['plan_unknown']);
  assert.deepEqual(M.executionStoppers(undefined, { routerId: null, actionType: null }, null), ['plan_unknown']);
  assert.deepEqual(M.executionStoppers({ blockedBy: [] }, { routerId: null, actionType: null }, null), []);
  // nothing blocks: the approve button is back
  assert.ok(changing(waitingDetail()).includes('Freigeben …'));
});

test('C2-H: breaker, router hold, fleet hold, cancel and escalate each have a button that only opens the dialog', () => {
  const ctl = controls();
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: FLEET_HOLD });
  const html = screen(s, { selected: WAITING.action_id, ctl: ctl.c });
  const got = steps(html);
  for (const l of ['Schutzschalter bestätigen …', 'Sperre aufheben …', 'Sperre der Flotte aufheben …', 'Vorgang abbrechen …', 'An Handbearbeitung übergeben …']) {
    assert.ok(got.includes(l), `${l}: ${got.join(',')}`);
  }
  assert.ok(!got.includes('Hängenden Vorgang beenden …'), 'a waiting record is not in flight');
  assert.equal(ctl.opened.length, 0, 'rendering opens nothing');
});

test('C2-H: without controls (latch shut or no admin) no admin step is offered', () => {
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: b => { FLEET_HOLD(b); b.write_path_released = false; } });
  assert.deepEqual(steps(screen(s, { selected: WAITING.action_id })), []);
  const u = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: FLEET_HOLD });
  assert.deepEqual(steps(screen(u, { selected: WAITING.action_id, isAdmin: false })), []);
});

test('C2-H: the mock answers the new steps like the routes', async () => {
  const w = M.createMockShWriteApi('released');
  assert.equal((await w.releaseHold(null)).code, 'fleet_hold_released');
  assert.equal((await w.releaseHold(WAITING.router_id)).code, 'hold_released');
  assert.equal((await w.acknowledgeBreaker(WAITING.router_id, 'service.restart', 'router:router')).code, 'breaker_acknowledged');
  await assert.rejects(w.releaseStuck(WAITING.action_id), e => e.details.reason === 'action_busy');
});

test('review of C2-H: without a loaded plan there is no approve button, and the stoppers of the plan count', () => {
  const none = screen(state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR, blockedBy: null }), { selected: WAITING.action_id });
  assert.ok(!changing(none).includes('Freigeben …'));
  assert.ok(changing(none).includes('Ablehnen …'));
  assert.ok(text(none).includes(M.reasonText('plan_unknown')));
  for (const c of ['history_unknown', 'no_active_dhcp_pool', 'dhcp_pool_unknown']) {
    const html = screen(state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR, blockedBy: [c] }), { selected: WAITING.action_id });
    assert.ok(!changing(html).includes('Freigeben …'), c);
    assert.ok(text(html).includes(M.reasonText(c)), c);
  }
});

test('1.59.9: with the plan the route gives a waiting restart, the tab offers "Freigeben …" unless a stopper is named', () => {
  // the real answer of plans?action_id=<id> (not an invented plan), found like shApi.ts does
  const real = M.parsePlans(R.plan_waiting.body).find(p => p.actionId === WAITING.action_id) ?? null;
  assert.ok(real, 'the route lists a plan for the waiting restart');
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR });
  s.plan = real;
  const stopped = screen(s, { selected: WAITING.action_id });
  assert.ok(!text(stopped).includes(M.reasonText('plan_unknown')));
  assert.ok(text(stopped).includes(M.reasonText('breaker_open')));
  assert.ok(!changing(stopped).includes('Freigeben …'));
  // the breaker acknowledged: the route's blocked_by is empty (tests/test_heal_plans_restart_v1599.py)
  s.plan = { ...real, blockedBy: [] };
  const free = screen(s, { selected: WAITING.action_id });
  assert.ok(changing(free).includes('Freigeben …'), changing(free).join(','));
});

test('review of C2-H, P3-4: a breaker part follows the model token rule', () => {
  for (const good of ['dnsmasq', 'eth0.1@br-lan', 'Radio0', 'wan:6']) assert.ok(M.BREAKER_PART_RE.test(good), good);
  for (const bad of ['', 'A B', '-x', 'x'.repeat(65), 'a/b']) assert.ok(!M.BREAKER_PART_RE.test(bad), bad);
});

// ── Disabled neighbours (docs 18.10): one confirmation per router ──

const NB = [{ token: `n${'0'.repeat(15)}1`, name: 'AP Garten' }, { token: `n${'a'.repeat(16)}`, name: null }];
function neighbourDialog(neighbours, flow) {
  const d = structuredClone(R.detail_waiting.body);
  d.neighbours_to_confirm = neighbours;
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR });
  s.detail = M.parseDetail(d);
  return screen(s, { selected: WAITING.action_id, ctl: controls({ dialog: TICKET, ...flow }).c });
}
const boxes = html => [...body(html).matchAll(/<input type="checkbox"([^>]*)>/g)].map(m => m[1]);

test('neighbours: each router has its own box naming it; the button waits for every box', () => {
  const key = NB.map(n => n.token).join(',');
  const none = neighbourDialog(NB, { ack: true });
  assert.equal(boxes(none).length, 3, 'saved config + two routers');
  const t = text(none);
  assert.ok(t.includes(M.neighbourAckText(NB[0])), 'named router');
  assert.ok(t.includes('Router „AP Garten“ ist abgeschaltet'));
  assert.ok(t.includes(M.neighbourAckText(NB[1])), 'router without a name');
  assert.match(t, /ohne anzeigbaren Namen \(Kennung n00000…\)|ohne anzeigbaren Namen \(Kennung naaaaa…\)/);
  assert.match(confirmOf(none).attrs, /disabled=""/, 'saved config ticked, routers not');
  const one = neighbourDialog(NB, { ack: true, neighbourKey: key, neighbourAcks: [NB[0].token] });
  assert.match(confirmOf(one).attrs, /disabled=""/, 'one of two');
  const both = neighbourDialog(NB, { ack: true, neighbourKey: key, neighbourAcks: NB.map(n => n.token) });
  assert.doesNotMatch(confirmOf(both).attrs, /disabled/);
  assert.equal(boxes(both).filter(a => /checked=""/.test(a)).length, 3);
  const noSaved = neighbourDialog(NB, { ack: false, neighbourKey: key, neighbourAcks: NB.map(n => n.token) });
  assert.match(confirmOf(noSaved).attrs, /disabled=""/, 'routers ticked, saved config not');
  // ticks of another list are not shown as ticked
  const stale = neighbourDialog(NB, { ack: true, neighbourKey: 'nzzz', neighbourAcks: NB.map(n => n.token) });
  assert.equal(boxes(stale).filter(a => /checked=""/.test(a)).length, 1);
  assert.match(confirmOf(stale).attrs, /disabled=""/);
});

test('neighbours: an empty list adds no box; an unreadable list blocks the approval with a note', () => {
  const empty = neighbourDialog([], { ack: true });
  assert.equal(boxes(empty).length, 1);
  assert.doesNotMatch(confirmOf(empty).attrs, /disabled/);
  for (const bad of [null, [{ token: 'x', name: null }]]) {
    const html = neighbourDialog(bad, { ack: true });
    assert.ok(text(html).includes(M.NEIGHBOURS_UNKNOWN_TEXT), JSON.stringify(bad));
    assert.match(body(html), /data-neighbours-unknown=""/);
    assert.match(confirmOf(html).attrs, /disabled=""/, JSON.stringify(bad));
  }
});

// ── 1.59.10: the refused step is visible on the screen (before only in the hidden live region) ──
const PROPOSED_ID = R.detail_proposed.body.action.action_id;
const REFUSED = { ok: false, text: 'Abgelehnt: Es liegt noch keine aktuelle Messung der Netzwerkdiagnose vor.', reason: 'netdiag_not_measured', step: 'preflight', actionId: PROPOSED_ID };

function proposedScreen(flow, lang, filters) {
  const s = state({ detail: 'detail_proposed', selected: PROPOSED_ID, mutate: CLEAR });
  const ctl = controls(flow).c;
  if (lang) ctl.lang = lang;
  ctl.onDismiss = noop;
  return screen(s, { selected: PROPOSED_ID, ctl, filters });
}

test('run 5: a refused preflight shows a notice next to its button, German and English; the button stays usable', () => {
  const html = body(proposedScreen({ result: REFUSED }));
  const notices = [...html.matchAll(/data-refusal-place="(\w+)"/g)].map(m => m[1]);
  assert.deepEqual(notices, ['detail'], 'one notice, in the record');
  assert.match(html, /data-refusal="netdiag_not_measured"/);
  const t = text(html);
  assert.ok(t.includes('Vorabprüfung abgelehnt'));
  assert.ok(t.includes('ein Messintervall nach dem Start'));
  const start = buttons(html).find(b => b.label === 'Vorabprüfung starten …');
  assert.ok(start, 'the button is there');
  assert.doesNotMatch(start.attrs, /disabled/);
  assert.ok(buttons(html).some(b => b.label === 'Hinweis schließen'));
  const en = text(body(proposedScreen({ result: REFUSED }, 'en')));
  assert.ok(en.includes('Preflight refused'));
  assert.ok(en.includes('Then start the preflight again.'));
});

test('a refused step of a record not shown gets its notice at the top', () => {
  const html = body(screen(state(), { ctl: controls({ result: { ...REFUSED, step: 'approve', reason: 'guard_refused' } }).c }));
  assert.deepEqual([...html.matchAll(/data-refusal-place="(\w+)"/g)].map(m => m[1]), ['top']);
  assert.ok(text(html).includes('Freigabe abgelehnt'));
});

test('a filter that hides the refused record moves its notice to the top', () => {
  const hidden = body(proposedScreen({ result: REFUSED }, undefined, { ...M.DEFAULT_LIST_FILTERS, routerId: `rtr_${'f'.repeat(32)}` }));
  assert.deepEqual([...hidden.matchAll(/data-refusal-place="(\w+)"/g)].map(m => m[1]), ['top']);
});

test('no client by lease: the approval says that a hand-made DNS entry stays unseen', () => {
  const a = { actionType: 'service.restart', params: { service: 'dnsmasq' }, expectedImpact: { clients_on_component: 0 } };
  assert.equal(M.staticDnsHint(a), true);
  assert.equal(M.staticDnsHint({ ...a, expectedImpact: { clients_on_component: 3 } }), false);
  assert.equal(M.staticDnsHint({ ...a, expectedImpact: { clients_on_component: null } }), false);
  assert.equal(M.staticDnsHint({ ...a, expectedImpact: null }), false);
  assert.equal(M.staticDnsHint({ ...a, params: { service: 'uhttpd' } }), false);
});

test('a success shows no refusal notice', () => {
  const html = body(proposedScreen({ result: { ok: true, text: 'Vorabprüfung gestartet.', reason: null, step: 'preflight', actionId: PROPOSED_ID } }));
  assert.doesNotMatch(html, /data-refusal=/);
});

// ── "Was würde blockieren" outside the planning, and the running verification ──
const WAITING_PLAN = R.plans.body.plans.find(p => p.action_id === WAITING.action_id);

/** The block "Was würde blockieren" up to the plan's preflight. */
function blockersOf(edit) {
  const raw = structuredClone(WAITING_PLAN);
  edit?.(raw);
  const s = state({ detail: 'detail_waiting', selected: WAITING.action_id, mutate: CLEAR });
  s.plan = M.parsePlans({ plans: [raw] })[0];
  const html = body(screen(s, { selected: WAITING.action_id }));
  const from = html.indexOf('Was würde blockieren');
  const part = html.slice(from, html.indexOf('Vorabprüfung des Plans', from));
  return { codes: [...part.matchAll(/data-code="([^"]+)"/g)].map(m => m[1]), t: text(part) };
}

test('a waiting restart: "Was würde blockieren" lists only blocked_by, without "Ausführbar"', () => {
  assert.ok(WAITING_PLAN.blockers.includes('not_in_planning') && WAITING_PLAN.blockers.includes('nothing_executable'));
  const seen = blockersOf();
  assert.deepEqual(seen.codes, WAITING_PLAN.blocked_by);
  assert.ok(!seen.t.includes('Ausführbar'));
  const none = blockersOf(p => { p.blocked_by = []; });
  assert.deepEqual(none.codes, []);
  assert.ok(none.t.includes('Der Server nennt nichts, das sperrt.'));
  // missing or unreadable is never "nothing blocks"
  const gone = blockersOf(p => { delete p.blocked_by; });
  assert.ok(gone.t.includes('unbekannt – nicht in der Antwort') && !gone.t.includes('nennt nichts'));
  const bad = blockersOf(p => { p.blocked_by = [7]; });
  assert.ok(bad.t.includes('1 Blocker nicht lesbar') && !bad.t.includes('nennt nichts'));
});

test('blockersView: planning states and unknown states keep every blocker', () => {
  const plan = { blockers: ['a', 'b'], blockersUnreadable: 1, blockedBy: ['b'], blockedByUnreadable: 0 };
  const PLANNING = ['detected', 'analyzed', 'proposed'];
  for (const st of M.ALL_STATES) {
    assert.deepEqual(M.blockersView({ ...plan, state: st }, null).codes, PLANNING.includes(st) ? ['a', 'b'] : ['b'], st);
  }
  assert.deepEqual(M.blockersView({ ...plan, state: null }, null), { planning: true, codes: ['a', 'b'], unreadable: 1 });
  assert.equal(M.blockersView({ ...plan, state: 'brand_new' }, null).planning, true);
  assert.equal(M.blockersView({ ...plan, state: null }, 'verifying').planning, false);
});

const T0 = 1796760000;
/** The recorded MANUAL record put back into its running verification (as the engine stores it then). */
function verifying(edit) {
  const b = structuredClone(R.detail_manual.body);
  const a = b.action;
  a.state = 'verifying';
  a.terminal = false;
  a.verification = { after: {}, before: {}, checks: [], result: null };
  a.verify = { ...a.verify, attribution: null, final: false, judged_at: null, outcome_at: null, verdict: null, binding_hash: null, started_at: T0 };
  a.history = [{ from_state: 'executing', to_state: 'verifying', ts: T0, actor: 'engine', reason: 'call_ok_done' }];
  edit?.(a);
  const s = state();
  s.detail = M.parseDetail(b);
  s.plan = null;
  s.planFor = MANUAL.action_id;
  const html = body(screen(s, { selected: MANUAL.action_id }));
  return { html, t: text(html), v: M.verifyingView(s.detail.action) };
}

test('verifying: earliest verdict, start and the measurement before, instead of empty values', () => {
  const { html, t, v } = verifying();
  assert.match(html, /data-verifying=/);
  assert.deepEqual(v, { startedAt: T0, safetyStartedAt: null, windowOpen: true, hasBefore: true, earliestAt: T0 + 600 });
  assert.ok(t.includes(`Nachprüfung läuft, Urteil frühestens ${M.timeText(T0 + 600)}`), t);
  assert.ok(t.includes(`Nachprüfung begonnen ${M.timeText(T0)}`));
  assert.ok(t.includes('Vorher-Messung vorhanden ja'));
  assert.ok(t.includes(M.VERIFYING_HINT));
  assert.ok(t.includes('Nachprüfung läuft, noch kein Urteil') && !t.includes('keine Nachprüfung'));
});

test('verifying: a lagging safety clock never moves the shown earliest verdict', () => {
  const { t, v } = verifying(a => { a.verify.started_at = T0 - 86400; });
  assert.equal(v.earliestAt, T0 + 600);
  assert.ok(t.includes(`${M.timeText(T0)} (Sicherheitsuhr: ${M.timeText(T0 - 86400)} )`), t);
});

test('verifying: without a measurement before or a started window no time is promised', () => {
  for (const edit of [a => { a.verify.before = null; }, a => { delete a.verify; }]) {
    const { t, v } = verifying(edit);
    assert.equal(v.earliestAt, null);
    assert.ok(t.includes('Vorher-Messung vorhanden nein') && t.includes(M.VERIFYING_NO_BEFORE));
    assert.ok(!t.includes('Urteil frühestens'));
  }
  const open = verifying(a => { a.verify.started_at = null; });
  assert.equal(open.v.earliestAt, null);
  assert.ok(open.t.includes(M.VERIFYING_NO_WINDOW));
  const odd = verifying(a => { a.verify.before = 'x'; });
  assert.ok(odd.t.includes('Vorher-Messung vorhanden unbekannt – nicht lesbar') || /Vorher-Messung vorhanden \S+ unbekannt/.test(odd.t), odd.t);
});

test('no verification notice in any other state', () => {
  assert.doesNotMatch(manualDetail(), /data-verifying/);
  assert.doesNotMatch(waitingDetail(), /data-verifying/);
});
