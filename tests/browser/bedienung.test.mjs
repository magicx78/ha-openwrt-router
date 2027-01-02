// What the panel does when an answer comes late, never, or a button is tapped
// twice (docs/browser-tests.md, C1 to C23; docs/panel-look.md, "Zustand einer Aktion").
// The real panel element with invented answers of Home Assistant, the clock in
// the test's hand.
import assert from 'node:assert/strict';
import { LOST, SNAPSHOT, flow, fold, held, open, openInHa, sees, tab, until } from './kit.mjs';

const phone = { phone: true };
const NEVER = () => new Promise(() => {});
const SLOW = /Home Assistant braucht zu lange für die Antwort/;
const GONE = 'Die Liste lässt sich gerade nicht laden.';

const DEVICES = {
  can_edit: true,
  total: 1,
  devices: [{
    mac: '02:00:00:00:00:21', ha_name: null, hostname: 'drucker-beispiel', ip: '192.0.2.21', manufacturer: null, vendor: null,
    random_mac: false, link: 'cable', router: null, record: null,
  }],
};

const SHOW_OTHERS = { de: /Kabelgeräte und ausgeschaltete Geräte/, en: /wired and switched-off devices/i };

/** Opens "Einfach" in the real element and shows the devices on a cable. */
async function knownDevices(page, answers, { lang = 'de' } = {}) {
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': SNAPSHOT, ...answers }, { lang });
  await page.clock.runFor(1_000);
  await page.getByRole('button', { name: SHOW_OTHERS[lang] }).click();
  await page.clock.runFor(500);
}

/** The list with one device of this name. */
const named = hostname => ({ ...DEVICES, devices: [{ ...DEVICES.devices[0], hostname }] });

/** A snapshot whose time moves on with every poll, as the real one does: that is what makes the cards load again. */
function ticking() {
  let polls = 0;
  return () => ({ ...SNAPSHOT, generated_at: new Date(Date.UTC(2026, 0, 1) + (polls++) * 30_000).toISOString() });
}

/**
 * Counts, inside the page, the requests for the list of devices that are open
 * at the same time. A request the panel has ended (its signal) is over at that
 * moment, as it is for the panel. Call it before the panel opens.
 */
async function openReads(page) {
  await page.addInitScript(() => {
    const open = new Set();
    const live = () => [...open].filter(r => !r.signal?.aborted).length;
    const reads = { most: 0, live };
    window.__reads = reads;
    const send = window.fetch.bind(window);
    window.fetch = (url, init) => {
      const answer = send(url, init);
      if (new URL(String(url), location.href).pathname === '/api/openwrt_router/devices') {
        const read = { signal: init?.signal };
        open.add(read);
        reads.most = Math.max(reads.most, live());
        answer.catch(() => undefined).finally(() => open.delete(read));
      }
      return answer;
    };
  });
  return {
    now: () => page.evaluate(() => window.__reads.live()),
    most: () => page.evaluate(() => window.__reads.most),
    // Forgets what was counted so far: while developing React shows every card twice, so the
    // first request is sent, ended and sent again. That is no second request of the panel.
    calm: () => page.evaluate(() => { window.__reads.most = window.__reads.live(); }),
  };
}

flow('C1 Keine Antwort beim Laden: nach 90 Sekunden ein Satz, nur eine Anfrage, dann von selbst', phone, async page => {
  let asked = 0;
  let answer = NEVER;
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': () => { asked += 1; return answer(); } });
  await page.clock.runFor(1_000);
  await sees(page, 'Dein Netzwerk wird geladen');
  await until(() => asked === 1, 'the first request');
  // two poll times pass: the open request is not joined by a second one
  await page.clock.runFor(80_000);
  assert.equal(asked, 1);
  await sees(page, 'Dein Netzwerk wird geladen');
  await page.clock.runFor(10_000);
  await sees(page.getByRole('alert'), SLOW, /Der nächste Versuch läuft von selbst/);
  answer = () => SNAPSHOT;
  await page.clock.runFor(31_000);
  await page.locator('.simple-tile').first().waitFor();
});

flow('C2 Eine Karte bekommt keine Antwort: nach 90 Sekunden ein Satz statt „Wird geladen“ für immer', phone, async page => {
  let asked = 0;
  let answer = NEVER;
  await knownDevices(page, { 'openwrt_router/devices': () => { asked += 1; return answer(); } });
  await until(() => asked >= 1, "the request for the list");
  await sees(page, 'Einen Moment');
  await page.clock.runFor(89_000);
  assert.equal(await page.getByText(GONE).count(), 0);
  await page.clock.runFor(2_000);
  await sees(page.getByRole('alert'), GONE);
  // the rest of the panel went on working meanwhile, and the list is there once there is an answer
  await page.locator('.simple-tile').first().waitFor();
  answer = () => DEVICES;
  await page.getByRole('button', { name: 'Weitere Geräte ausblenden' }).tap();
  await page.getByRole('button', { name: /Kabelgeräte und ausgeschaltete Geräte/ }).tap();
  await page.clock.runFor(500);
  await sees(page, /1 Gerät am Kabel oder gerade nicht gesehen/);
});

flow('C3 „Aufwecken“ zweimal getippt: ein Auftrag, nach 8 Sekunden „dauert länger“, kein Abbruch', phone, async page => {
  const sent = [];
  let late = held();
  await knownDevices(page, {
    'openwrt_router/devices': DEVICES,
    'openwrt_router/devices/wake': (_url, request) => { sent.push(request.postDataJSON()); return late.answer(); },
  });
  await page.getByText('drucker-beispiel').tap();
  const wake = page.getByRole('button', { name: 'Aufwecken' });
  await wake.waitFor();
  // two taps in the same moment, before the page could draw anything in between
  await wake.evaluate(el => { el.click(); el.click(); });
  const busy = page.getByRole('button', { name: 'Sendet …' });
  await busy.waitFor();
  assert.equal(await busy.isDisabled(), true);
  await busy.tap({ force: true });
  await page.clock.runFor(7_000);
  assert.equal(await page.getByText(/dauert länger als sonst/).count(), 0);
  await page.clock.runFor(2_000);
  await sees(page, 'Das dauert länger als sonst. Es läuft noch, bitte warte.');
  // a write is never given up by the panel: after three minutes it still runs
  await page.clock.runFor(180_000);
  await busy.waitFor();
  assert.equal(await page.getByText(SLOW).count(), 0);
  assert.deepEqual(sent, [{ mac: '02:00:00:00:00:21' }]);
  late.send({ near: true });
  await sees(page, /Wecksignal gesendet/);
  // done: the next tap is a new order
  late = held();
  await wake.tap();
  await busy.waitFor();
  assert.equal(sent.length, 2);
  late.send({ status: 500, body: {} });
  await sees(page, /Das hat nicht geklappt|nicht senden/);
  await page.getByRole('button', { name: 'Erneut versuchen' }).waitFor();
});

flow('C4 Antwort kommt, nachdem die Karte zu ist: kein Fehler, die nächste Aktion geht', phone, async page => {
  const sent = [];
  const first = held();
  let answer = first.answer;
  await knownDevices(page, {
    'openwrt_router/devices': DEVICES,
    'openwrt_router/devices/wake': (_url, request) => { sent.push(request.postDataJSON()); return answer(); },
  });
  await page.getByText('drucker-beispiel').tap();
  await page.getByRole('button', { name: 'Aufwecken' }).tap();
  await page.getByRole('button', { name: 'Sendet …' }).waitFor();
  // the list is closed while the order is on its way
  await page.getByRole('button', { name: 'Weitere Geräte ausblenden' }).tap();
  await page.getByText('drucker-beispiel').waitFor({ state: 'detached' });
  first.send({ near: true });
  await page.clock.runFor(1_000);
  answer = () => ({ near: false });
  await page.getByRole('button', { name: /Kabelgeräte und ausgeschaltete Geräte/ }).tap();
  await page.getByText('drucker-beispiel').tap();
  await page.getByRole('button', { name: 'Aufwecken' }).tap();
  await sees(page, /kommt aber wahrscheinlich nicht an/);
  assert.equal(sent.length, 2);
});

const ROOM = (id, name, signal) => ({
  id, name, signal, quality: signal >= -65 ? 'good' : 'poor', router: 'Beispiel-Gateway', band: '5g', at: 1_800_000_000,
  confirmed: true, better: null, near: null,
});
const HOME = rooms => ({ device: null, devices: [], areas: [], routers: 2, rooms, advice: [] });

flow('C5 „Raum löschen“ zweimal getippt: ein Auftrag, der nächste Tipp ist ein neuer', phone, async page => {
  const sent = [];
  let rooms = [ROOM('w', 'Wohnzimmer', -52), ROOM('b', 'Bad', -80), ROOM('f', 'Flur', -60)];
  let late = held();
  await openInHa(page, {
    'openwrt_topology/snapshot': SNAPSHOT,
    'openwrt_router/placement': () => HOME(rooms),
    'openwrt_router/placement/remove': (_url, request) => { sent.push(request.postDataJSON()); return late.answer(); },
  });
  const card = await fold(page, 'Router richtig aufstellen');
  const remove = card.getByRole('button', { name: 'Bad löschen' });
  await remove.waitFor();
  // two taps in the same moment, before the page could draw anything in between
  await remove.evaluate(el => { el.click(); el.click(); });
  await until(() => sent.length >= 1, 'the order to forget the room');
  await page.waitForTimeout(300);
  assert.deepEqual(sent, [{ id: 'b' }]);
  rooms = rooms.filter(r => r.id !== 'b');
  late.send(HOME(rooms));
  await remove.waitFor({ state: 'detached' });
  // done: the next tap is a new order
  late = held();
  await card.getByRole('button', { name: 'Flur löschen' }).tap();
  await until(() => sent.length === 2, 'the second order');
  assert.deepEqual(sent[1], { id: 'f' });
  late.send(HOME(rooms.filter(r => r.id !== 'f')));
  await card.getByRole('button', { name: 'Flur löschen' }).waitFor({ state: 'detached' });
});

flow('C6 Neues Gerät, „erlauben“ doppelt geklickt: die Frage nach dem Namen bleibt, nichts ist entschieden', { view: 'simple' }, async page => {
  await open(page, 'newmock');
  const card = await fold(page, 'Neue Geräte');
  await sees(card, '3 neue Geräte: Kennst du sie?');
  const allow = card.getByRole('button', { name: 'Anderes Gerät, erlauben' });
  await allow.scrollIntoViewIfNeeded();
  const box = await allow.boundingBox();
  // a double click as a hand does it: the row gives way to the form, and the second click lands on what is there now
  await page.mouse.dblclick(box.x + box.width / 2, box.y + box.height / 2);
  const name = card.getByRole('textbox');
  await name.waitFor();
  await page.waitForTimeout(500);
  assert.equal(await name.count(), 1);
  assert.match(await name.getAttribute('placeholder'), /Annas-Handy/);
  // one click on the form still allows
  await card.locator('form').getByRole('button', { name: 'Erlauben' }).click();
  await name.waitFor({ state: 'detached' });
  await allow.waitFor({ state: 'detached' });
  await card.getByText(/Schon entschieden \(4\)/).waitFor();
});

flow('C7 Die alte Antwort kommt nach dem nächsten Abruf: die neue Liste bleibt, nie zwei Anfragen zugleich', phone, async page => {
  let asked = 0;
  let waiting = true;
  const first = held();
  const reads = await openReads(page);
  await knownDevices(page, {
    'openwrt_topology/snapshot': ticking(),
    'openwrt_router/devices': () => { asked += 1; return waiting ? first.answer() : named('Neuer-Stand'); },
  });
  await until(() => asked >= 1, 'the first request for the list');
  await sees(page, 'Einen Moment');
  assert.equal(await reads.now(), 1, 'one request is open');
  await reads.calm();
  waiting = false;
  const before = asked;
  // the next snapshot arrives and asks for the list again, the first answer is still open
  await page.clock.runFor(32_000);
  await page.waitForTimeout(500);
  first.send(named('Alter-Stand'));
  await page.clock.runFor(500);
  // the wish of the snapshot is kept: the list is read again and that answer is the one on the screen
  await until(() => asked > before, 'the list is read again after the open request');
  await sees(page, 'Neuer-Stand');
  await page.waitForTimeout(500);
  assert.equal(await page.getByText('Alter-Stand').count(), 0, 'the older answer is not what stays');
  assert.deepEqual(await page.getByRole('button', { name: 'Weitere Geräte ausblenden' }).locator('xpath=..').locator('.simple-device__name').allTextContents(), ['Neuer-Stand']);
  assert.equal(await reads.most(), 1, 'never two requests for the list at the same time');
  // and it goes on: the next snapshot brings the next list, again alone
  const then = asked;
  await page.clock.runFor(30_000);
  await until(() => asked > then, 'the next refresh');
  assert.equal(await reads.most(), 1);
});

flow('C8 Keine Antwort auf die Liste: „Erneut versuchen“ ist da und bringt die aktuelle Liste', phone, async page => {
  let asked = 0;
  let answer = NEVER;
  const reads = await openReads(page);
  await knownDevices(page, {
    'openwrt_topology/snapshot': ticking(),
    'openwrt_router/devices': () => { asked += 1; return answer(); },
  });
  await until(() => asked >= 1, 'the request for the list');
  assert.equal(await reads.now(), 1, 'one request is open');
  await reads.calm();
  // three snapshots pass meanwhile: no further request joins the open one
  await page.clock.runFor(89_000);
  await page.waitForTimeout(300);
  assert.equal(await reads.most(), 1, 'one open request while there is no answer');
  assert.equal(await page.getByText(GONE).count(), 0);
  await page.clock.runFor(2_000);
  const alert = page.getByRole('alert').filter({ hasText: GONE });
  await alert.waitFor();
  const retry = alert.getByRole('button', { name: 'Erneut versuchen' });
  await retry.waitFor();
  const before = asked;
  answer = () => named('Neuer-Stand');
  await retry.tap();
  await page.clock.runFor(500);
  await sees(page, 'Neuer-Stand', /1 Gerät am Kabel oder gerade nicht gesehen/);
  assert.equal(await page.getByText(GONE).count(), 0);
  assert.ok(asked > before, 'the tap sent a new request');
  assert.equal(await reads.most(), 1);
});

flow('C9 Liste zu, wieder auf, Ansicht gewechselt: kein Abruf bleibt offen, keine alte Antwort taucht auf', phone, async page => {
  let asked = 0;
  let waiting = true;
  const first = held();
  const reads = await openReads(page);
  await knownDevices(page, {
    'openwrt_topology/snapshot': ticking(),
    'openwrt_router/devices': () => { asked += 1; return waiting ? first.answer() : named('Neuer-Stand'); },
  });
  await until(() => asked >= 1, 'the first request');
  assert.equal(await reads.now(), 1, 'one request is open');
  await reads.calm();
  waiting = false;
  // closed while the answer is open: the request is ended, not left behind
  await page.getByRole('button', { name: 'Weitere Geräte ausblenden' }).tap();
  assert.equal(await reads.now(), 0, 'the open request ends with the list');
  await page.getByRole('button', { name: SHOW_OTHERS.de }).tap();
  await page.clock.runFor(500);
  await sees(page, 'Neuer-Stand');
  // the answer nobody waits for any more changes nothing
  first.send(named('Alter-Stand'));
  await page.clock.runFor(500);
  await page.waitForTimeout(300);
  assert.equal(await page.getByText('Alter-Stand').count(), 0);
  assert.equal(await reads.most(), 1);
  // over to "Experte" and back: the list is gone with the view, and nothing is asked for it there
  const sent = asked;
  await page.getByRole('button', { name: 'Experte', exact: true }).first().tap();
  await page.locator('.topo-view, .topo-app').first().waitFor();
  await page.clock.runFor(61_000);
  await page.waitForTimeout(300);
  assert.equal(asked, sent, 'no request for a list that is not shown');
  assert.equal(await reads.now(), 0);
});

// ── Ein Auftrag ohne Bestätigung (Q11.2) ─────────────────────────────────

const WORDS = {
  de: {
    wake: 'Aufwecken', busy: 'Sendet …', retry: 'Erneut versuchen',
    unclear: 'Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob das Gerät schon aufgewacht ist.',
    failed: /ließ sich nicht senden|Versuche es|noch einmal/, sent: /Wecksignal gesendet/, admins: 'Aufwecken dürfen nur Administratoren.',
  },
  en: {
    wake: 'Wake up', busy: 'Sending …', retry: 'Try again',
    unclear: 'Home Assistant has not sent a confirmation yet. First check whether the device has already woken up.',
    failed: /could not be sent|Try again|try again/, sent: /Wake-up signal sent/i, admins: 'Only administrators may wake up devices.',
  },
};
const SIZES = [['Handy 360', { phone: true, width: 360 }], ['Computer 1280', { view: 'simple' }]];

for (const lang of ['de', 'en']) {
  for (const [size, options] of SIZES) {
    flow(`C10 „Aufwecken“ ohne Bestätigung (504), ${lang}, ${size}: ein Auftrag, „unklar“ statt „gescheitert“, kein „Erneut versuchen“`, { ...options, lang }, async page => {
      const w = WORDS[lang];
      const sent = [];
      let answer = () => ({ status: 504, body: {} });
      await knownDevices(page, {
        'openwrt_router/devices': DEVICES,
        'openwrt_router/devices/wake': (_url, request) => { sent.push(request.postDataJSON()); return answer(); },
      }, { lang });
      await page.getByText('drucker-beispiel').click();
      const area = page.locator('.record-wake');
      const wake = area.getByRole('button', { name: w.wake, exact: true });
      await wake.click();
      await sees(area.getByRole('alert'), w.unclear);
      assert.equal(await area.getByText(w.failed).count(), 0, 'nothing says "failed" or "send it again"');
      assert.equal(await area.getByRole('button', { name: w.retry }).count(), 0);
      assert.equal(await wake.isEnabled(), true, 'the person decides, after looking at the device');
      // nothing is sent again by itself, also not minutes later
      await page.clock.runFor(180_000);
      await page.waitForTimeout(300);
      assert.deepEqual(sent, [{ mac: '02:00:00:00:00:21' }]);
      await sees(area.getByRole('alert'), w.unclear);
      // the technical line is there on request, not in the sentence
      assert.match(await area.locator('.tech-detail code').textContent(), /HTTP 504/);
      // a tap after that is a new order of the person, and its confirmation only says "sent"
      answer = () => ({ near: true });
      await wake.click();
      await sees(area, w.sent);
      assert.equal(sent.length, 2);
      assert.equal(await area.getByText(w.unclear).count(), 0);
    });
  }
}

flow('C11 „Aufwecken“: Verbindung bricht ab, dann eine klare Ablehnung: erst „unklar“, dann der Grund, nie ein zweiter Auftrag', phone, async page => {
  const w = WORDS.de;
  const sent = [];
  let answer = () => LOST;
  await knownDevices(page, {
    'openwrt_router/devices': DEVICES,
    'openwrt_router/devices/wake': (_url, request) => { sent.push(request.postDataJSON()); return answer(); },
  });
  await page.getByText('drucker-beispiel').tap();
  const area = page.locator('.record-wake');
  const wake = area.getByRole('button', { name: w.wake, exact: true });
  // two taps in the same moment, and the connection is gone before an answer
  await wake.evaluate(el => { el.click(); el.click(); });
  await sees(area.getByRole('alert'), w.unclear);
  assert.equal(await area.getByRole('button', { name: w.retry }).count(), 0);
  await page.clock.runFor(120_000);
  await page.waitForTimeout(300);
  assert.equal(sent.length, 1);
  // Home Assistant answers and refuses: that is a clear end with its reason, and trying again does not help
  answer = () => ({ status: 403, body: {} });
  await wake.tap();
  await sees(area.getByRole('alert'), w.admins);
  assert.equal(await area.getByRole('button', { name: w.retry }).count(), 0);
  assert.equal(await area.getByText(w.unclear).count(), 0);
  // an answer that says "failed" is a failure: only there "Erneut versuchen" is offered
  answer = () => ({ status: 500, body: {} });
  await wake.tap();
  await sees(area.getByRole('alert'), /Das Wecksignal ließ sich nicht senden/);
  await area.getByRole('button', { name: w.retry }).waitFor();
  assert.equal(sent.length, 3);
});

flow('C12 Antwort 504 kommt, nachdem die Liste zu ist: kein Hinweis in der neuen Ansicht, kein zweiter Auftrag', phone, async page => {
  const sent = [];
  const late = held();
  await knownDevices(page, {
    'openwrt_router/devices': DEVICES,
    'openwrt_router/devices/wake': (_url, request) => { sent.push(request.postDataJSON()); return late.answer(); },
  });
  await page.getByText('drucker-beispiel').tap();
  await page.getByRole('button', { name: 'Aufwecken' }).tap();
  await page.getByRole('button', { name: 'Sendet …' }).waitFor();
  await page.getByRole('button', { name: 'Weitere Geräte ausblenden' }).tap();
  await page.getByText('drucker-beispiel').waitFor({ state: 'detached' });
  late.send({ status: 504, body: {} });
  await page.clock.runFor(1_000);
  await page.waitForTimeout(300);
  assert.equal(await page.getByText(/noch keine Bestätigung|nicht senden|Wecksignal gesendet/).count(), 0);
  // opened again: a fresh button without a result of the old order
  await page.getByRole('button', { name: SHOW_OTHERS.de }).tap();
  await page.getByText('drucker-beispiel').tap();
  await page.getByRole('button', { name: 'Aufwecken' }).waitFor();
  assert.equal(await page.locator('.record-wake .action-note').count(), 0);
  assert.equal(sent.length, 1);
});

flow('C13 Name speichern ohne Bestätigung (504): „noch nicht bestätigt“ statt „nicht gespeichert“, ein Auftrag', phone, async page => {
  const sent = [];
  await knownDevices(page, {
    'openwrt_router/devices': DEVICES,
    'openwrt_router/devices/record': (_url, request) => { sent.push(request.postDataJSON()); return { status: 504, body: {} }; },
  });
  await page.getByText('drucker-beispiel').tap();
  await page.getByRole('button', { name: 'Name und Notiz ändern' }).tap();
  await page.getByLabel('Name', { exact: true }).fill('Drucker im Flur');
  await page.getByRole('button', { name: 'Speichern', exact: true }).tap();
  await sees(page.getByRole('alert'), /Home Assistant hat das Speichern noch nicht bestätigt/);
  assert.equal(await page.getByText(/Nicht gespeichert/).count(), 0);
  await page.clock.runFor(120_000);
  await page.waitForTimeout(300);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].name, 'Drucker im Flur');
  // the form is still there with what was typed
  assert.equal(await page.getByLabel('Name', { exact: true }).inputValue(), 'Drucker im Flur');
});

// ── Die fünf Karten mit eigenem Zustand laden wie die Geräteliste (Q11, Rest) ──

const OWN_LISTS = {
  'Internet-Pause': 'openwrt_topology/internet_pause',
  'Änderungen': 'openwrt_router/changes',
  'WLAN-Nachtruhe': 'openwrt_router/night_rest',
  'Urlaubsmodus': 'openwrt_router/vacation',
  'Neue Geräte': 'openwrt_router/new_devices',
};

flow('C14 Fünf Karten ohne Antwort: kein weiterer Abruf neben dem offenen, danach genau einer', { view: 'simple' }, async page => {
  const asked = Object.fromEntries(Object.values(OWN_LISTS).map(route => [route, 0]));
  const first = Object.fromEntries(Object.values(OWN_LISTS).map(route => [route, held()]));
  let waiting = true;
  const answers = Object.fromEntries(Object.values(OWN_LISTS).map(route => [route, () => {
    asked[route] += 1;
    // no such module: the card stays away, which is all this flow needs
    return waiting ? first[route].answer() : { status: 404, body: { message: 'not found' } };
  }]));
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': ticking(), ...answers });
  await page.clock.runFor(1_000);
  for (const [card, route] of Object.entries(OWN_LISTS)) await until(() => asked[route] >= 1, `the first request of ${card}`);
  await page.waitForTimeout(500);
  // while developing React shows every card twice: that first pair is not a second request of the panel
  const before = { ...asked };
  // two more snapshots arrive, each one a wish for new data
  // (after 90 seconds the read limit ends the open request, that is flow C1)
  await page.clock.runFor(80_000);
  await page.waitForTimeout(500);
  assert.deepEqual(asked, before, 'no request beside the open one');
  // the open request ends: the wish that waited is asked once, not once per snapshot
  waiting = false;
  for (const late of Object.values(first)) late.send({ status: 404, body: { message: 'not found' } });
  await page.clock.runFor(500);
  for (const [card, route] of Object.entries(OWN_LISTS)) await until(() => asked[route] > before[route], `${card} asks again after the open request`);
  await page.waitForTimeout(500);
  for (const [card, route] of Object.entries(OWN_LISTS)) assert.equal(asked[route], before[route] + 1, `${card}: one request for the wishes that waited`);
});

// ── Eine Antwort, die vor dem Umschalten gefragt wurde (Korrekturrunde 1.87.0) ──

/**
 * Opens one card of "Einfach", keeps back the next answer after the card is
 * shown, switches with one confirmed order, then delivers the old answer. The
 * card has to stay as the order left it, and no second order may leave.
 */
async function oldAnswerAfterSwitch(page, { title, read, write, before, after, answer = after, was, tap, now }, lang = 'de') {
  let asked = 0;
  let state = before;
  let late = null;
  const sent = [];
  await page.clock.install();
  await openInHa(page, {
    'openwrt_topology/snapshot': ticking(),
    [read]: () => {
      asked += 1;
      if (!late || late.route) return state;
      late.route = asked;
      return late.answer();
    },
    [write]: (_url, request) => { sent.push(request.postDataJSON()); state = after; return answer; },
  }, { lang });
  await page.clock.runFor(1_000);
  const card = await fold(page, title);
  await was(card).waitFor();
  // from now on: the next request of the card goes out and its answer waits
  const old = held();
  late = old;
  for (let i = 0; i < 40 && !late.route; i++) {
    await page.clock.runFor(10_000);
    await page.waitForTimeout(50);
  }
  assert.ok(late.route, 'a request was on its way before the order');
  await tap(card);
  await page.clock.runFor(500);
  await now(card).waitFor();
  assert.equal(await was(card).count(), 0);
  // the answer from before the order arrives after it
  old.send(before);
  await page.waitForTimeout(300);
  await page.clock.runFor(500);
  await page.waitForTimeout(300);
  assert.equal(await was(card).count(), 0, 'the old answer does not come back');
  await now(card).waitFor();
  assert.equal(sent.length, 1, 'one order, none of its own accord');
  return sent[0];
}

const NIGHT = enabled => ({
  state: enabled ? 'waiting' : 'off', enabled, start: '23:00', end: '06:00', days: [0, 1, 2, 3, 4, 5, 6], can_manage: true,
  networks: [{ ssid: 'Beispiel-Gast', selected: true, guest: true, on: true, routers: 3, blocked: null, not_switchable: [], devices: 1, night_devices: [], own_device: false }],
  until: null, skipped: false, next_start: enabled ? '2026-12-29T23:00:00+01:00' : null, waking: [],
});

const NIGHT_WORDS = {
  de: { title: 'WLAN-Nachtruhe', off: 'Nachtruhe ausschalten', setUp: 'Einrichten' },
  en: { title: 'Wi-Fi night rest', off: 'Turn off night rest', setUp: 'Set up' },
};

for (const lang of ['de', 'en']) for (const width of [360, 1280]) {
  const w = NIGHT_WORDS[lang];
  flow(`C15 Nachtruhe ausgeschaltet, dann kommt die alte Antwort: sie bleibt aus, ein Auftrag (${lang}, ${width} px)`, { view: 'simple', lang, width }, async page => {
    const button = name => card => card.getByRole('button', { name, exact: true });
    const order = await oldAnswerAfterSwitch(page, {
      title: w.title, read: 'openwrt_router/night_rest', write: 'openwrt_router/night_rest/settings',
      before: NIGHT(true), after: NIGHT(false), was: button(w.off), tap: card => button(w.off)(card).click(), now: button(w.setUp),
    }, lang);
    assert.equal(order.enabled, false);
  });
}

const PAUSE = state => ({ can_manage: false, gateways: [{ id: 'gw', name: 'Beispiel-Gateway', enabled: true, can_switch: true, error: null, devices: [{ id: 'a', name: 'Kinder-Tablet', state }] }] });
const AWAY = active => ({
  active, since: active ? '2026-12-31T08:00:00+01:00' : null, until: active ? '2027-01-10T18:00:00+01:00' : null, waking: false, can_manage: true, set_up: true,
  networks: [], ports: [], ports_option: false, targets: [], chosen: { networks: [], ports: [], notify: [] }, vpn: 'running', cloud: false, external_url: false,
  security: true, auto_channel: false, night_rest: false, off: { networks: [], ports: [] }, late: [], news: [], last: null,
});
const CHANGED = (status, more = {}) => ({
  id: 'a', ts: 1767200000, action: 'wifi.disable', kind: 'wifi', name: 'Beispiel-Gast', before: true, after: false, detail: {}, bands: [], routers: ['Gateway'],
  refs: ['ref_a'], origin: 'user', user: 'Erika', ok: true, status, confirm: false, undo_of: null, undone_at: null, redo: null, redo_confirm: false, ...more,
});
const KNOCKS = state => ({
  enabled: true, strict: false, phones: [], can_block: false,
  devices: [{
    id: 'd1', state, name: 'Beispiel-Tablet', named: false, vendor: null, mac: '02:00:00:00:00:01', ip: '192.0.2.40', private: true, link: 'wifi', router: 'AP Wohnzimmer',
    ssid: 'Beispiel-Heim', first: 1767200000, last: 1767200000, decided: state === 'open' ? null : 1767200100, here: true, own: false, like_blocked: false, guess: 'Annas Tablet', internet_off: false,
  }],
});
const USED = on => ({
  generated_at: 1767200000, verdict: { state: 'unmeasured', reason: null, directions: [] }, now: { down_bps: null, up_bps: null, cause: null }, day: null,
  devices: { state: on ? 'starting' : 'off', routers_on: on ? 2 : 0, routers: 2, all_wifi: on, measured_s: 0, rows: [] },
});
const WEEK = notify => ({
  generated_at: 1767200000, time_zone: 'Europe/Berlin', settings: { notify }, reports: [],
  current: {
    start: '2025-12-29', end: '2026-01-04', final: false, recorded_from: null, coverage: { ratio: 0.99, incidents: 0.99 }, days: [], routers: [],
    devices_peak: 3, new_devices: { count: 0, items: [] }, incidents: { info: 0, warning: 0, critical: 0, groups: [], items: [], items_total: 0 },
  },
});
const TESTED = on => ({ state: on ? 'ready' : 'off', router_tests: on, interval_s: 900, packets_per_test: 6, can_change: true, routers: [] });

const button = name => card => card.getByRole('button', { name });
const LIKE_NIGHT = {
  'Internet-Pause': {
    title: 'Internet-Pause', read: 'openwrt_topology/internet_pause', write: 'openwrt_topology/internet_pause/switch', before: PAUSE('online'), after: PAUSE('paused'),
    was: button('Internet für Kinder-Tablet pausieren'), now: button('Internet für Kinder-Tablet freigeben'),
  },
  'Urlaubsmodus': {
    title: 'Urlaubsmodus', read: 'openwrt_router/vacation', write: 'openwrt_router/vacation/stop', before: AWAY(true), after: AWAY(false),
    was: button('Wir sind wieder da'), now: button('Urlaub vorbereiten'),
  },
  'Änderungen': {
    title: 'Änderungen', read: 'openwrt_router/changes', write: 'openwrt_router/changes/undo',
    before: { changes: [CHANGED('undoable')] }, after: { changes: [CHANGED('back', { undone_at: 1767200100 })] },
    was: button(/^Rückgängig/), now: card => card.getByText(/^Zurückgenommen um/),
  },
  'Neue Geräte': {
    title: 'Neue Geräte', read: 'openwrt_router/new_devices', write: 'openwrt_router/new_devices/decide', before: KNOCKS('open'), after: KNOCKS('allowed'),
    was: button('Ja, das ist es'), now: card => card.getByText(/Schon entschieden \(1\)/),
  },
  'Internet-Nutzung': {
    title: 'Internet-Nutzung', read: 'openwrt_router/usage', write: 'openwrt_router/usage/enable', before: USED(false), after: USED(true),
    was: button('Verbrauch je Gerät messen'), now: card => card.getByText(/Die Messung je Gerät läuft an/).first(),
  },
  'Wochenbericht': {
    title: 'Wochenbericht', read: 'openwrt_router/weekly', write: 'openwrt_router/weekly/settings', before: WEEK(false), after: WEEK(true), answer: { notify: true },
    was: card => card.getByRole('checkbox', { checked: false }), now: card => card.getByRole('checkbox', { checked: true }),
  },
  'Verbindung der Router': {
    title: 'Verbindung der Router', read: 'openwrt_topology/diagnostics/links', write: 'openwrt_topology/diagnostics/settings', before: TESTED(true), after: TESTED(false), answer: {},
    was: button('Prüfung ausschalten'), now: button('Prüfung einschalten'),
  },
};

for (const [name, steps] of Object.entries(LIKE_NIGHT)) {
  flow(`C16 ${name}: die alte Antwort kommt nach dem Auftrag und ändert nichts mehr`, { view: 'simple' }, async page => {
    await oldAnswerAfterSwitch(page, { ...steps, tap: card => steps.was(card).click() });
  });
}

flow('C17 Protokoll: eine alte Antwort schaltet „Kommen und Gehen“ nicht wieder an', {}, async page => {
  const settings = (assistant, presence) => ({ enabled: true, presence, assistant, since: 1767200000, bytes: 0, oldest_day: null, problems: [], not_stored: [] });
  const old = held();
  const sent = [];
  let waiting = false;
  await openInHa(page, {
    'openwrt_topology/snapshot': SNAPSHOT,
    'openwrt_router/log/settings': (_url, request) => {
      if (request.method() === 'GET') {
        if (sent.length === 0) return settings(true, true);
        waiting = true;
        return old.answer();
      }
      sent.push(request.postDataJSON());
      // the first order is refused, so the card asks what is in force now
      return sent.length === 1 ? { status: 507, body: { code: 'not_stored' } } : settings(false, false);
    },
  });
  await tab(page, 'Protokoll');
  const row = (name, checked) => page.getByRole('switch', { name, checked });
  await row('KI darf mitlesen', true).click();
  await until(() => waiting, 'the settings are asked again after the refusal');
  await row('Auch Kommen und Gehen der Geräte', true).click();
  await row('Auch Kommen und Gehen der Geräte', false).waitFor();
  old.send(settings(false, true));
  await page.waitForTimeout(500);
  await row('Auch Kommen und Gehen der Geräte', false).waitFor();
  assert.deepEqual(sent, [{ assistant: false }, { presence: false }]);
});

flow('C18 Neues Gerät, zwei schnelle einzelne Tipps auf „erlauben“: die Frage nach dem Namen bleibt, nichts ist entschieden', { view: 'simple' }, async page => {
  await open(page, 'newmock');
  const card = await fold(page, 'Neue Geräte');
  const allow = card.getByRole('button', { name: 'Anderes Gerät, erlauben' });
  await allow.scrollIntoViewIfNeeded();
  const before = await allow.boundingBox();
  // the worst place: where the button of the form will lie
  await allow.click();
  const send = card.locator('form').getByRole('button', { name: 'Erlauben' });
  const after = await send.boundingBox();
  await page.waitForTimeout(700);
  await card.locator('form').getByRole('button', { name: 'Abbrechen' }).click();
  await allow.waitFor();
  await page.waitForTimeout(700);
  const x = Math.max(before.x, after.x) + 8;
  const y = (Math.max(before.y, after.y) + Math.min(before.y + before.height, after.y + after.height)) / 2;
  assert.ok(y > before.y && y < before.y + before.height && y > after.y && y < after.y + after.height, 'both buttons lie at this place');
  await page.mouse.click(x, y);
  await page.mouse.click(x, y); // a click of its own, not the second half of a double click
  await card.getByRole('textbox').waitFor();
  await page.waitForTimeout(700);
  assert.equal(await card.getByRole('textbox').count(), 1);
  // a tap after reading allows
  await send.click();
  await card.getByText(/Schon entschieden \(4\)/).waitFor();
});

flow('C19 Router in der Konfiguration zweimal schnell angetippt: er geht auf, keine Sicherung startet', { view: 'expert', phone: true, width: 360 }, async page => {
  await open(page, 'configmock');
  await tab(page, 'Konfiguration');
  await page.locator('.cfg-rrow__name').first().waitFor();
  const names = await page.locator('.cfg-rrow__name').allInnerTexts();
  assert.ok(names.length > 1);
  const save = page.getByRole('button', { name: 'Jetzt sichern' });
  const back = page.getByRole('button', { name: /Alle Router/ });
  let met = 0;
  for (const name of names) {
    const row = page.locator('.cfg-rrow--open').filter({ has: page.locator('.cfg-rrow__name', { hasText: name }) });
    // where "Jetzt sichern" will lie once this router is open
    await row.locator('.cfg-rrow__name').click();
    await save.first().waitFor();
    await page.waitForTimeout(700);
    const target = await save.first().boundingBox();
    const open = await save.first().isEnabled();
    await back.click();
    await row.waitFor();
    await page.waitForTimeout(700);
    const box = await row.boundingBox();
    const x = target.x + target.width / 2;
    const y = target.y + target.height / 2;
    if (!open || y < box.y || y > box.y + box.height) continue;
    met += 1;
    await page.mouse.click(x, y);
    await page.mouse.click(x, y);
    await back.waitFor();
    const started = await page.getByText(/Backup wird erstellt|Backup läuft/).first().waitFor({ timeout: 1_500 }).then(() => true, () => false);
    assert.equal(started, false, name);
    await back.click();
    await row.waitFor();
    await page.waitForTimeout(700);
  }
  assert.ok(met > 0, 'one row lies where "Jetzt sichern" will be');
});

for (const [name, opener, title, steps] of [
  ['Version exportieren', 'Export', 'Version exportieren', ['Export beantragen']],
  ['Wiederherstellung', /Wiederherstell/, /^Wiederherstellung vorbereiten/, ['Version prüfen', 'Weiter', 'Weiter']],
]) {
  flow(`C20 ${name} mit der Tastatur: der Fokus bleibt nach jedem Schritt im Dialog, Escape schließt`, {}, async page => {
    await open(page, 'configmock');
    await tab(page, 'Konfiguration');
    await page.locator('.cfg-rrow__name').first().click();
    const box = page.getByRole('dialog', { name: title });
    const button = page.getByRole('button', { name: opener, exact: true }).first();
    await button.waitFor();
    for (let done = 1; done <= steps.length; done += 1) {
      await button.focus();
      await page.keyboard.press('Enter');
      await box.waitFor();
      for (const step of steps.slice(0, done)) {
        const go = box.getByRole('button', { name: step, exact: true });
        await until(() => go.isEnabled(), step);
        await go.focus();
        assert.ok(await go.evaluate(el => el.getRootNode().activeElement === el), `„${step}“ hat den Fokus vor der Eingabetaste`);
        await page.keyboard.press('Enter');
        await page.waitForTimeout(900);
        assert.ok(await box.evaluate(el => el.contains(el.getRootNode().activeElement)), `Fokus im Dialog nach „${step}“`);
      }
      await page.keyboard.press('Escape');
      await box.waitFor({ state: 'detached' });
    }
  });
}

/** Does the dialog hold the focus, and on what. */
const focusIn = box => box.evaluate(el => {
  const at = el.getRootNode().activeElement;
  return { inside: el.contains(at), name: at === el ? 'dialog' : (at?.getAttribute('aria-label') || at?.closest('label')?.innerText || at?.innerText || at?.tagName || 'nothing').trim().slice(0, 50) };
});

/** Walks once around the dialog with Tab and once back; returns the stops of both ways. */
async function around(page, box, where) {
  const ways = [];
  for (const key of ['Tab', 'Shift+Tab']) {
    const seen = [];
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press(key);
      const { inside, name } = await focusIn(box);
      assert.ok(inside, `${where}: ${key} ging auf „${name}“ außerhalb des Dialogs`);
      if (seen.length > 1 && name === seen[0]) break;
      seen.push(name);
    }
    assert.ok(seen.length > 0 && seen.length < 40, `${where}: ${key} kommt herum`);
    ways.push(seen);
  }
  assert.deepEqual([...ways[1]].sort(), [...ways[0]].sort(), `${where}: beide Richtungen erreichen dasselbe`);
  return ways[0];
}

for (const [name, opener, title, steps] of [
  ['Version exportieren', 'Export', 'Version exportieren', [null, 'Export beantragen']],
  ['Wiederherstellung', /Wiederherstell/, /^Wiederherstellung vorbereiten/, [null, 'Version prüfen', 'Weiter', 'Weiter']],
]) {
  flow(`C21 ${name}: Tab und Umschalt+Tab bleiben im Dialog, Escape führt zum Knopf zurück`, {}, async page => {
    await open(page, 'configmock');
    await tab(page, 'Konfiguration');
    await page.locator('.cfg-rrow__name').first().click();
    const button = page.getByRole('button', { name: opener, exact: true }).first();
    const box = page.getByRole('dialog', { name: title });
    // right after opening, each way out on its own
    for (const key of ['Tab', 'Shift+Tab']) {
      await button.focus();
      await page.keyboard.press('Enter');
      await box.waitFor();
      assert.ok((await focusIn(box)).inside, 'Fokus beim Öffnen');
      await page.keyboard.press(key);
      assert.ok((await focusIn(box)).inside, `${key} gleich nach dem Öffnen`);
      await page.keyboard.press('Escape');
      await box.waitFor({ state: 'detached' });
      await page.waitForTimeout(300);
      assert.ok(await button.evaluate(el => el.getRootNode().activeElement === el), 'Fokus zurück am Knopf');
    }
    await page.keyboard.press('Enter');
    await box.waitFor();
    for (const step of steps) {
      if (step) {
        const go = box.getByRole('button', { name: step, exact: true });
        await go.click();
        await page.waitForTimeout(900);
      }
      const stops = await around(page, box, step ?? 'Anfang');
      assert.ok(stops.includes('Schließen'), stops.join(', '));
      // the lock of a button (no tick yet) moves the end of the dialog: a fresh tick moves it again
      const tick = box.getByRole('checkbox').first();
      if (await tick.count() && !(await tick.isChecked())) {
        await tick.check();
        await around(page, box, `${step} mit Haken`);
      }
    }
    await page.keyboard.press('Escape');
    await box.waitFor({ state: 'detached' });
    await page.waitForTimeout(300);
    assert.ok(await button.evaluate(el => el.getRootNode().activeElement === el), 'Fokus zurück am Knopf nach allen Schritten');
  });
}

flow('C22 Klick neben einen Dialog, der offen bleibt: Tab führt wieder hinein, Escape schließt', {}, async page => {
  await open(page, 'configmock');
  await tab(page, 'Konfiguration');
  const button = page.getByRole('button', { name: 'Verschlüsselung einrichten' });
  await button.click();
  const box = page.getByRole('dialog', { name: 'Archive verschlüsseln' });
  await box.waitFor();
  await page.mouse.click(5, 450);
  assert.equal((await focusIn(box)).inside, false, 'der Klick nimmt dem Dialog den Fokus');
  await page.keyboard.press('Shift+Tab');
  assert.ok((await focusIn(box)).inside);
  await page.mouse.click(5, 450);
  await page.keyboard.press('Escape');
  await box.waitFor({ state: 'detached' });
  await page.waitForTimeout(300);
  assert.ok(await button.evaluate(el => el.getRootNode().activeElement === el), 'Fokus zurück am Knopf');
});

flow('C23 Erste Sicherung zu früh (429): beide Knöpfe gesperrt bis zum Ablauf, kein Auftrag von selbst', {}, async page => {
  await open(page);
  await page.getByRole('button', { name: 'Enterprise', exact: true }).first().waitFor();
  // the example data, only the order to back up is answered here: twice too early, then done
  await page.evaluate(async () => {
    const { installConfigMock } = await import('/src/enterprise/config/register.ts');
    const { MOCK_HASS, createMockConfigApi } = await import('/src/enterprise/config/configMock.ts');
    const { createConfigApi } = await import('/src/enterprise/config/configApi.ts');
    window.__orders = 0;
    const hass = () => MOCK_HASS;
    const { backup } = createConfigApi(hass, {
      fetch: async () => {
        window.__orders += 1;
        return window.__orders < 3
          ? Response.json({ code: 'rate_limited', retryable: true }, { status: 429, headers: { 'Retry-After': '30' } })
          : Response.json({ backup_id: `bkp_${'0a1b2c3d'.repeat(4)}`, created: true, status: 'ok' });
      },
    });
    installConfigMock(hass, { ...createMockConfigApi('default', { delayMs: 0 }), backup });
  });
  await tab(page, 'Konfiguration');
  const row = page.locator('.cfg-rrow__name').filter({ hasText: 'AP Garage' }).first();
  const buttons = page.getByRole('button', { name: 'Jetzt sichern', exact: true });
  const orders = () => page.evaluate(() => window.__orders);
  const locked = async () => {
    await page.getByText('Noch keine Versionen gespeichert.').first().waitFor();
    const all = await buttons.evaluateAll(els => els.map(el => el.disabled));
    assert.equal(all.length, 2);
    assert.equal(all[0], all[1], 'beide Knöpfe gleich');
    return all[0];
  };
  await page.clock.install();
  await row.click();
  assert.equal(await locked(), false);

  // the lower button starts it, both are locked, and a click that gets through anyway sends nothing
  await buttons.last().click();
  await sees(page, /Zu früh nach der letzten Sicherung von Hand/);
  assert.equal(await locked(), true);
  await buttons.evaluateAll(els => els.forEach(el => el.click()));
  await page.clock.runFor(10_000);
  assert.equal(await orders(), 1);

  // closing the router and opening it again does not lift the lock, and the page says why
  await page.getByRole('button', { name: /Alle Router/ }).click();
  await page.clock.runFor(1_000);
  await row.click();
  assert.equal(await locked(), true);
  await sees(page, /Wieder möglich ab \d\d:\d\d:\d\d/);
  await page.clock.runFor(18_000);
  assert.equal(await locked(), true, 'nach 29 Sekunden');
  await page.clock.runFor(2_000);
  assert.equal(await locked(), false, 'nach 31 Sekunden');
  await page.clock.runFor(60_000);
  assert.equal(await orders(), 1, 'kein Auftrag von selbst');

  // the upper button: two clicks in the same moment are one order, and it locks both again
  await buttons.first().evaluate(el => { el.click(); el.click(); });
  await sees(page, /Zu früh nach der letzten Sicherung von Hand/);
  assert.equal(await locked(), true);
  assert.equal(await orders(), 2);
  await page.clock.runFor(31_000);
  // an order that is not refused leaves no lock
  await buttons.first().click();
  // the view reads again after the order, step by step on the test's clock
  let free = false;
  for (let i = 0; i < 20 && !free; i++) {
    await page.clock.runFor(200);
    await page.waitForTimeout(50);
    free = !await locked();
  }
  assert.equal(await orders(), 3);
  assert.ok(free, 'frei nach einer angenommenen Sicherung');
});
