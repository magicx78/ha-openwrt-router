// Q11.3: the seven read paths, one by one. What a person sees when Home
// Assistant does not answer, answers late, or answers just in time.
// Time is the page's own clock (page.clock), so 90 s take a moment.
import assert from 'node:assert/strict';
import { SNAPSHOT, flow, fold, held, nav, openInHa, sees, tab, until } from './kit.mjs';

const SLOW = /Home Assistant braucht zu lange für die Antwort/;
const RETRY = 'Erneut versuchen';
const DOWN = { status: 503, body: { code: 'not_running', message: 'not running' } };

/** [name, tab, routes, what the module says to a 503] */
const TABS = [
  ['Konfiguration', 'Konfiguration', 'openwrt_topology/config/*', 'Der Configuration Manager ist noch nicht bereit.'],
  ['WiFi Intelligence', 'WiFi Intelligence', 'openwrt_router/enterprise/wifi/*', /WiFi Intelligence ist nicht verfügbar/],
  ['Zeitreise', 'Protokoll', 'openwrt_router/enterprise/timemachine/*', null],
  ['Traffic Analytics', 'Traffic Analytics', 'openwrt_topology/traffic/*', /Traffic Analytics ist nicht verfügbar/],
  ['Netzwerkdiagnose', 'Netzwerkdiagnose', 'openwrt_topology/diagnostics/*', 'Die Netzwerkdiagnose läuft nicht.'],
  ['Security Center', 'Security Center', 'openwrt_topology/security/*', 'Das Security Center läuft nicht.'],
];

async function settle(page, ms) {
  await page.clock.runFor(ms);
  await page.waitForTimeout(250);
}

async function openTab(page, name, title) {
  const panel = await tab(page, title);
  if (name === 'Zeitreise') await panel.getByRole('button', { name: 'Zeitreise', exact: true }).click();
  return panel;
}

for (const [name, title, routes, downText] of TABS) {
  flow(`L1 ${name}: keine Antwort, nach 90 s ein Satz und „Erneut versuchen“, kein Abruf daneben`, {}, async page => {
    const asked = [];
    let answer = () => new Promise(() => {});
    await page.clock.install();
    await openInHa(page, {
      'openwrt_topology/snapshot': SNAPSHOT,
      [routes]: url => { asked.push(url.pathname); return answer(); },
    });
    await settle(page, 1_000);
    const panel = await openTab(page, name, title);
    await settle(page, 2_000);
    const first = asked.length;
    assert.ok(first >= 1, 'the tab asks when it opens');

    // 89 s: still waiting, and no further request beside the open ones
    await settle(page, 86_000);
    assert.equal(await panel.getByText(SLOW).count(), 0, 'no sentence before the limit');
    assert.equal(asked.length, first, `no request beside the open ones (${asked.join(', ')})`);

    // past 90 s: the sentence and the button
    await settle(page, 3_000);
    await panel.getByText(SLOW).first().waitFor();
    const retry = panel.getByRole('button', { name: RETRY }).first();
    await retry.waitFor();

    // "Erneut versuchen" asks again, and a clear answer replaces the sentence
    answer = () => DOWN;
    const before = asked.length;
    await retry.click();
    await until(() => asked.length > before, `${name} asks again`);
    await settle(page, 1_000);
    assert.equal(await panel.getByText(SLOW).count(), 0, 'the sentence goes with the new answer');
    if (downText) await sees(panel, downText);
  });

  flow(`L2 ${name}: Antwort kurz vor der Grenze gilt`, {}, async page => {
    const asked = [];
    const late = held();
    await page.clock.install();
    await openInHa(page, {
      'openwrt_topology/snapshot': SNAPSHOT,
      [routes]: url => { asked.push(url.pathname); return late.answer(); },
    });
    await settle(page, 1_000);
    const panel = await openTab(page, name, title);
    await settle(page, 85_000);
    assert.equal(await panel.getByText(SLOW).count(), 0);
    late.send(DOWN);
    await settle(page, 1_000);
    if (downText) await sees(panel, downText);
    // the limit of the answered request never fires
    await settle(page, 10_000);
    assert.equal(await panel.getByText(SLOW).count(), 0, 'an answer in time is no timeout');
  });

  flow(`L3 ${name}: verlassen, während der Abruf offen ist`, {}, async page => {
    const asked = [];
    const late = held();
    await page.clock.install();
    await openInHa(page, {
      'openwrt_topology/snapshot': SNAPSHOT,
      [routes]: url => { asked.push(url.pathname); return late.answer(); },
    });
    await settle(page, 1_000);
    await openTab(page, name, title);
    await settle(page, 5_000);
    const first = asked.length;
    await nav(page, 'Topologie');
    await settle(page, 2_000);
    late.send(DOWN);
    // well past the limit: nothing of the left tab shows, nothing is asked for it
    // (in steps: the panel's own refresh needs real time for each answer)
    for (let i = 0; i < 12; i++) await settle(page, 10_000);
    assert.equal(await page.getByText(SLOW).count(), 0, 'no sentence of a tab that was left');
    assert.equal(asked.length, first, `a left tab asks no more (${asked.slice(first).join(', ')})`);
  });
}

flow('L1 Internet-Protokoll: keine Antwort, nach 90 s ein Satz und „Erneut versuchen“', { phone: true }, async page => {
  const asked = [];
  let answer = () => new Promise(() => {});
  await page.clock.install();
  await openInHa(page, {
    'openwrt_topology/snapshot': SNAPSHOT,
    'openwrt_topology/internet_log': url => { asked.push(url.search); return answer(); },
  });
  await settle(page, 1_000);
  const card = await fold(page, 'Internet-Protokoll');
  await settle(page, 2_000);
  const first = asked.length;
  assert.ok(first >= 1);
  await settle(page, 86_000);
  assert.equal(await card.getByRole('button', { name: RETRY }).count(), 0, 'still waiting before the limit');
  assert.equal(asked.length, first, 'no request beside the open ones');
  await settle(page, 3_000);
  await sees(card, 'Das Protokoll konnte nicht geladen werden.');
  const retry = card.getByRole('button', { name: RETRY });
  await retry.waitFor();
  const before = asked.length;
  await retry.click();
  await until(() => asked.length > before, 'the log asks again');
});
