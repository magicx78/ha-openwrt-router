// What the panel does when an answer comes late, never, or a button is tapped
// twice (docs/browser-tests.md, C1 to C6; docs/panel-look.md, "Zustand einer Aktion").
// The real panel element with invented answers of Home Assistant, the clock in
// the test's hand.
import assert from 'node:assert/strict';
import { SNAPSHOT, flow, fold, held, open, openInHa, sees, until } from './kit.mjs';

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

/** Opens "Einfach" in the real element and shows the devices on a cable. */
async function knownDevices(page, answers) {
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': SNAPSHOT, ...answers });
  await page.clock.runFor(1_000);
  await page.getByRole('button', { name: /Kabelgeräte und ausgeschaltete Geräte/ }).tap();
  await page.clock.runFor(500);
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
