// Backups by hand in both views (docs/browser-tests.md, D1 to D4): what the
// answer confirms, what a failed reload looks like, and the wait after a 429.
// The real panel element; every order that leaves the page is counted.
import assert from 'node:assert/strict';
import { SNAPSHOT, flow, fold, nav, openInHa, sees, tab, until } from './kit.mjs';

const CONFIG = 'openwrt_topology/config';
const RID = { A: `rtr_${'a1'.repeat(16)}`, B: `rtr_${'b2'.repeat(16)}` };
const ID = `bkp_${'0a1b2c3d'.repeat(4)}`;
const OK = { json: { backup_id: ID, created: true, status: 'ok' } };
const TOO_EARLY = { status: 429, headers: { 'Retry-After': '30' }, json: { code: 'rate_limited', retryable: true } };

const version = id => ({
  backup_id: id, router_id: RID.A, created_at: '2026-01-01T10:00:00Z', status: 'ok', reason: 'manual', backup_type: 'full_archive',
  artifacts: [], validation: { state: 'valid' }, warnings: [],
});
const router = (id, name) => ({
  router_id: id, name, enabled: true, status: 'ok', running: false, last_backup_at: '2026-01-01T10:00:00Z', versions: 1,
  capability: { state: 'available' }, drift: null, openwrt_version: '24.10.0',
});

/** Two routers; `answer(id, n)` is what Home Assistant says to the n-th order, `state.broken` ends the overview. */
async function panel(page, answer) {
  const state = { orders: [], overviews: 0, broken: false };
  const one = { router_id: RID.A, enabled: true, capabilities: {}, acl: { offerable: [] } };
  const routes = Object.fromEntries(Object.values(RID).flatMap(id => [
    [`${CONFIG}/routers/${id}`, { ...one, router_id: id }],
    [`${CONFIG}/routers/${id}/versions`, () => ({ versions: [version(`bkp_${'1'.repeat(32)}`)] })],
    [`${CONFIG}/routers/${id}/drift`, { state: 'clean', report: null, acks: [] }],
  ]));
  await page.clock.install();
  await openInHa(page, {
    'openwrt_topology/snapshot': SNAPSHOT,
    ...routes,
    [`${CONFIG}/approvals`]: { approvals: [] },
    [`${CONFIG}/encryption`]: { enabled: false },
    [`${CONFIG}/overview`]: () => {
      state.overviews += 1;
      return state.broken ? { status: 500, body: { code: 'internal' } }
        : { provider: 'config_manager', pending_approvals: 0, routers: [router(RID.A, 'Router Anna'), router(RID.B, 'Router Bert')] };
    },
  });
  await page.route(/\/config\/routers\/[^/]+\/backup$/, route => {
    const id = route.request().url().includes(RID.A) ? 'A' : 'B';
    state.orders.push(id);
    return route.fulfill(answer(id, state.orders.length));
  });
  await page.clock.runFor(1_000);
  return state;
}

/** Lets the clock of the page run until `where` can be seen: the answers need real time. */
async function comes(page, where) {
  for (let i = 0; i < 60; i++) {
    if (await where.isVisible()) return;
    await page.clock.runFor(100);
    await page.waitForTimeout(30);
  }
  assert.fail(`never seen: ${where}`);
}
const step = async (page, ms) => { await page.clock.runFor(ms); await page.waitForTimeout(150); };

async function expertRouter(page, name) {
  await tab(page, 'Konfiguration');
  const row = page.locator('.cfg-rrow__name').filter({ hasText: name });
  await comes(page, row);
  await row.click();
  await comes(page, page.getByRole('heading', { name: 'Versionen' }));
  await step(page, 500);
  return page.getByRole('button', { name: 'Jetzt sichern', exact: true });
}

const RUBBISH = [['HTML statt einer Antwort', { contentType: 'text/html', body: '<html>Anmeldung geheim</html>' }], ['{}', { json: {} }]];
for (const [what, rubbish] of RUBBISH) {
  flow(`D1 „Einfach“, ${what}: nicht bestätigt, kein zweiter Auftrag, der Knopf führt zur Versionsliste`, { phone: true }, async page => {
    const state = await panel(page, id => (id === 'A' ? rubbish : OK));
    const card = await fold(page, 'Router-Sicherungen');
    await comes(page, card.getByRole('button', { name: 'Alle Router jetzt sichern' }));
    await card.getByRole('button', { name: 'Alle Router jetzt sichern' }).tap();
    await comes(page, card.getByText(/1 von 2 Routern neu gesichert und bestätigt/));
    await sees(card, /Die Sicherung ist nicht bestätigt/);
    assert.equal(await card.getByText('✓').filter({ hasText: /gesichert\./ }).count(), 0, 'kein Erfolg');
    assert.equal(await page.getByText(/geheim/).count(), 0);
    // what may be there already is not offered as missing
    await card.getByRole('button', { name: 'Alle Router jetzt sichern' }).waitFor();
    await step(page, 9_000);
    assert.deepEqual(state.orders, ['A', 'B']);
    await card.getByRole('button', { name: 'Versionsliste ansehen' }).tap();
    const list = card.locator('details').filter({ hasText: 'Router Anna' });
    await comes(page, list.locator('.backups-item').first());
    assert.ok(await list.locator('summary').evaluate(el => el.getRootNode().activeElement === el), 'Fokus an der Liste');
    assert.deepEqual(state.orders, ['A', 'B']);
  });
}

flow('D2 Nachladen schlägt fehl: der alte Stand ist gekennzeichnet, in „Einfach“ und „Experte“', { view: 'simple' }, async page => {
  const state = await panel(page, () => OK);
  const card = await fold(page, 'Router-Sicherungen');
  const save = card.getByRole('button', { name: 'Alle Router jetzt sichern' });
  await comes(page, save);
  const stale = page.getByRole('alert').filter({ hasText: /Das ist noch der Stand von .*Er ließ sich nicht neu laden/ });
  assert.equal(await stale.count(), 0);
  state.broken = true;
  await save.click();
  await comes(page, stale);
  await sees(card, '✓ 2 Router sind gesichert.', 'Router Anna');
  const asked = state.overviews;
  state.broken = false;
  await stale.getByRole('button', { name: 'Neu laden' }).click();
  await until(() => state.overviews > asked, 'the overview is read again');
  await stale.waitFor({ state: 'detached' });

  await page.getByRole('button', { name: 'Experte', exact: true }).first().click();
  await expertRouter(page, 'Router Anna');
  state.broken = true;
  await page.getByRole('button', { name: 'Aktualisieren' }).click();
  await comes(page, stale);
  await sees(page, 'Router Anna');
  state.broken = false;
  await stale.getByRole('button', { name: 'Neu laden' }).click();
  await stale.waitFor({ state: 'detached' });
  assert.deepEqual(state.orders, ['A', 'B'], 'lesen sichert nichts');
});

flow('D3 „Experte“: bestätigt, unvollständig, fehlgeschlagen und nicht bestätigt sind vier Sätze', {}, async page => {
  const answers = [{ json: {} }, { json: { ...OK.json, status: 'partial' } }, { json: { ...OK.json, status: 'failed' } }, OK];
  const state = await panel(page, (_id, n) => answers[n - 1]);
  const save = await expertRouter(page, 'Router Anna');
  const said = [/Sicherung nicht bestätigt/, /Nur ein Teil wurde gesichert/, /Die Sicherung ist fehlgeschlagen/, /Die neue Version ist bestätigt/];
  for (const [i, text] of said.entries()) {
    await save.click();
    await comes(page, page.getByText(text));
    for (const other of said.filter(t => t !== text)) assert.equal(await page.getByText(other).count(), 0, `${text} allein`);
    if (i === 0) {
      await page.getByRole('button', { name: 'Versionsliste ansehen' }).click();
      assert.ok(await page.getByRole('heading', { name: 'Versionen' }).evaluate(el => el.getRootNode().activeElement === el));
    }
    await step(page, 1_000);
    assert.equal(state.orders.length, i + 1, 'ein Klick, ein Auftrag');
  }
});

flow('D4 Zu früh (429): eine Wartezeit für beide Ansichten, der andere Router bleibt frei', { view: 'simple' }, async page => {
  let early = true;
  const state = await panel(page, id => (id === 'A' && early ? TOO_EARLY : OK));
  let card = await fold(page, 'Router-Sicherungen');
  const all = () => card.getByRole('button', { name: 'Alle Router jetzt sichern' });
  await comes(page, all());
  const begin = await page.evaluate(() => Date.now());
  const until30 = async ms => step(page, begin + ms - await page.evaluate(() => Date.now()));
  await all().click();
  const missing = card.getByRole('button', { name: 'Die fehlenden noch einmal sichern' });
  await comes(page, missing);
  await sees(card, /1 von 2 Routern neu gesichert und bestätigt/, /Wieder möglich ab \d\d:\d\d:\d\d/);
  assert.equal(await missing.isDisabled(), true);
  assert.deepEqual(state.orders, ['A', 'B']);

  // over to "Experte": the same wait for A, none for B
  await page.getByRole('button', { name: 'Experte', exact: true }).first().click();
  const save = await expertRouter(page, 'Router Anna');
  assert.equal(await save.isDisabled(), true, 'A wartet auch in „Experte“');
  await sees(page, /Wieder möglich ab \d\d:\d\d:\d\d/);
  await save.evaluate(el => el.click());
  await page.getByRole('button', { name: /Alle Router/ }).click();
  await step(page, 800);
  await page.locator('.cfg-rrow__name').filter({ hasText: 'Router Bert' }).click();
  await step(page, 800);
  assert.equal(await save.isDisabled(), false, 'B ist frei');
  await save.click();
  await comes(page, page.getByText(/Die neue Version ist bestätigt/));
  assert.deepEqual(state.orders, ['A', 'B', 'B']);

  // and back: the card is new, the wait is not
  await nav(page, 'Einst.');
  await page.getByRole('button', { name: 'Einfach', exact: true }).first().click();
  card = await fold(page, 'Router-Sicherungen');
  await comes(page, all());
  await sees(card, /Die nächste Sicherung von Hand geht erst ab/);
  // all routers together: A is left out, B goes
  await all().click();
  await comes(page, missing);
  assert.deepEqual(state.orders, ['A', 'B', 'B', 'B']);
  assert.equal(await missing.isDisabled(), true);

  // the time alone frees the button and sends nothing
  await until30(29_000);
  assert.equal(await missing.isDisabled(), true, 'nach 29 Sekunden');
  early = false;
  await until30(38_000);
  assert.equal(await missing.isDisabled(), false, 'danach frei');
  await sees(card, /Die Wartezeit ist vorbei/);
  await step(page, 9_000);
  assert.deepEqual(state.orders, ['A', 'B', 'B', 'B'], 'kein Auftrag von selbst');
  await missing.evaluate(el => { el.click(); el.click(); });
  await comes(page, card.getByText('✓ 2 Router sind gesichert.'));
  assert.deepEqual(state.orders, ['A', 'B', 'B', 'B', 'A'], 'zwei Klicks im selben Augenblick, ein Auftrag');
});
