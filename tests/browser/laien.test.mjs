// Zehn Abläufe für Laien, Ansicht „Einfach“ auf einem Handy mit Fingertipp.
// A1 (ersten Router hinzufügen) ist ein Dialog von Home Assistant und wird in
// tests/test_setup_guide.py Schritt für Schritt durchlaufen.
// Übersicht aller Abläufe: docs/browser-tests.md.
import assert from 'node:assert/strict';
import { SNAPSHOT, flow, fold, open, openInHa, sees, tab } from './kit.mjs';

const phone = { phone: true };
const tap = (where, name) => where.getByRole('button', { name }).filter({ visible: true }).first().tap();

flow('A2 Internetstatus verstehen: Zustand lesen, Knopf drücken, Rat bekommen', phone, async page => {
  await open(page, 'helpmock=provider');
  await page.locator('.simple-tile').filter({ hasText: 'Internet' }).filter({ hasText: 'Internet läuft' }).waitFor();
  await tap(page, 'Mein Internet geht nicht');
  await sees(page, /Es liegt wahrscheinlich am Internetanbieter/, 'Das kannst du tun', 'Das wurde geprüft', /Internet: keine Antwort/);
  await page.getByRole('button', { name: 'Noch einmal prüfen' }).waitFor();
});

for (const [kind, verdict] of [
  ['ok', /^Zu Hause läuft alles/],
  ['main_down', /^Der Hauptrouter „.+“ antwortet nicht\.$/],
  ['device', /^Es liegt an diesem Gerät/],
]) {
  flow(`A2 Internetstatus verstehen: der eine Satz stimmt (${kind})`, phone, async page => {
    await open(page, `helpmock=${kind}`);
    await tap(page, 'Mein Internet geht nicht');
    await page.locator('.help-answer__title').waitFor();
    assert.match(await page.locator('.help-answer__title').innerText(), verdict);
  });
}

flow('A2 Internetstatus verstehen: WLAN läuft, und zwei Dinge sind anzusehen', phone, async page => {
  await open(page);
  await sees(page.locator('.simple-tile').filter({ hasText: /^WLAN/ }), 'WLAN läuft');
  await sees(page.locator('.simple-hero__todo'), 'Bitte sieh dir unten 2 Dinge an.');
});

flow('A2 Internetstatus verstehen: Entwarnung erst, wenn alle Karten geladen sind', phone, async page => {
  const healthy = structuredClone(SNAPSHOT);
  healthy.nodes.find(n => n.role === 'gateway').attributes.ping_ms = 12;
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': healthy });
  await page.clock.runFor(1_000);
  await sees(page.locator('.simple-tile'), 'Internet läuft');
  assert.equal(await page.locator('.simple-hero__todo').count(), 0);
  await page.clock.runFor(5_000);
  await sees(page.locator('.simple-hero__todo'), 'Du musst nichts tun.');
});

flow('A3 WLAN-Problem erkennen: drei Karten sagen, was los ist und was hilft', phone, async page => {
  await open(page, 'tune=auto&choicemock&troublemock');
  const tuning = await fold(page, 'WLAN-Abstimmung');
  await sees(tuning, /Überschneidungen/, /Es wird nichts an den Routern verändert/);
  const choice = await fold(page, 'Geräte am besten Router');
  await sees(choice, /2 Geräte sind nicht gut verbunden/, /Was du tun kannst: WLAN am Gerät kurz aus- und wieder einschalten/);
  await sees(page.locator('.simple-fold__head').filter({ hasText: 'Sorgenkinder' }), /6 Geräte fliegen immer wieder raus/);
});

flow('A3 WLAN-Problem erkennen: „Mein WLAN ist langsam“ führt zu den Karten, die helfen', phone, async page => {
  await open(page, 'tune=auto&choicemock');
  await tap(page, 'Mein WLAN ist langsam');
  const help = page.locator('.simple-tasks__choice');
  await sees(help, /Suche zuerst dein Gerät unter „Geräte“/);
  await tap(help, 'Geräte am besten Router');
  await sees(page, /Was du tun kannst: WLAN am Gerät kurz aus- und wieder einschalten/);
});

flow('A4 Instabiles Gerät finden: Name, Grund oder Vermutung, Rat', phone, async page => {
  await open(page, 'troublemock');
  const card = await fold(page, 'Sorgenkinder');
  await sees(card, 'Fernseher Schlafzimmer', /41-mal rausgeflogen/, /Vermutung: Der Empfang ist oft schwach/, /Grund: Die Anmeldung am WLAN scheitert/);
  const devices = await card.locator('.simple-list > li').count();
  assert.ok(devices > 0);
  for (const text of await card.locator('.simple-list > li').allInnerTexts()) {
    assert.match(text, /(Grund|Vermutung|Grund unbekannt): \S/, text);
    assert.match(text, /Was du tun kannst: \S/, text);
  }
  await tap(card, 'Alle anzeigen');
  await sees(card, 'Weniger anzeigen');
  const all = await card.locator('.simple-list > li').count();
  assert.ok(all > devices, `${devices} Geräte, nach „Alle anzeigen“ ${all}`);
});

flow('A5 Neues Gerät einordnen: Namen geben, erlauben, wieder zurücknehmen', phone, async page => {
  await open(page, 'newmock');
  const card = await fold(page, 'Neue Geräte');
  await sees(card, '3 neue Geräte: Kennst du sie?', 'Galaxy-Tab');
  await tap(card, 'Erlauben');
  await card.getByRole('textbox').fill('Tablet Besuch');
  await tap(card, 'Erlauben');
  await sees(card, '2 neue Geräte: Kennst du sie?');
  await card.getByText(/Schon entschieden/).tap();
  await sees(card, 'Tablet Besuch');
  await tap(card, 'Zurücknehmen');
  await sees(card, '3 neue Geräte: Kennst du sie?');
});

flow('A6 Gäste-WLAN nutzen: QR-Code zeigen und wieder verbergen', phone, async page => {
  await open(page);
  const card = await fold(page, 'Gäste-WLAN');
  await tap(card, 'QR-Code zeigen');
  await sees(card, /Mit der Kamera des Handys scannen/, 'nur-ein-beispiel', /Verschwindet nach zwei Minuten/);
  const code = card.locator('svg, canvas, img').filter({ visible: true });
  const sizes = await code.evaluateAll(all => all.map(el => el.getBoundingClientRect().width));
  assert.ok(Math.max(...sizes) >= 150, `der QR-Code ist zu klein zum Scannen: ${sizes}`);
  assert.ok((await card.locator('.guest-qr__dark').getAttribute('d')).length > 500, 'der QR-Code ist leer');
  await tap(card, 'Ausblenden');
  await card.getByText('nur-ein-beispiel').waitFor({ state: 'hidden' });
});

flow('A7 WLAN-Passwort ändern: wählen, vorschlagen, bestätigen, Geräteliste', phone, async page => {
  await open(page, 'wifipassmock');
  const card = await fold(page, 'WLAN-Passwort ändern');
  await tap(card, 'Sicheres Passwort vorschlagen');
  await tap(card, 'Weiter');
  await sees(card, 'Wähle zuerst das WLAN aus.');
  await card.getByRole('combobox').selectOption({ index: 1 });
  await tap(card, 'Weiter');
  await sees(card, /Passwort von „Familie“ jetzt ändern\?/, /kommt das alte Passwort nach etwa vier Minuten von selbst zurück/);
  await tap(card, 'Jetzt ändern');
  await sees(card, 'Alle Router prüfen');
  await card.getByText('Das neue Passwort von „Familie“ gilt auf 3 Routern.').filter({ visible: true }).first().waitFor({ timeout: 30_000 });
  await sees(card, /4 Geräte fehlen noch/);
});

flow('A7 WLAN-Passwort ändern: gesperrt geht es nicht weiter', phone, async page => {
  await open(page, 'wifipassmock=locked');
  const card = await fold(page, 'WLAN-Passwort ändern');
  await sees(card, 'Noch gesperrt.');
  assert.equal(await card.getByRole('button', { name: 'Weiter' }).isDisabled(), true);
});

flow('A8 Router-Update vorbereiten: prüfen, lesen was passiert, abbrechen', phone, async page => {
  await open(page, 'firmwaremock');
  const card = await fold(page, 'Router-Updates');
  assert.equal(await card.getByRole('checkbox', { name: /Backup/ }).isChecked(), true, 'das Backup ist vorgewählt');
  await tap(card, 'Alle 3 Router aktualisieren');
  await sees(card, /Dabei wird noch nichts geändert/);
  await card.getByText('3 Router können aktualisiert werden').waitFor({ timeout: 30_000 });
  await sees(card, /Der Hauptrouter kommt zuletzt/, /Vor jedem Router wird ein Backup gemacht/, /Nimm keinen Router vom Strom/);
  await tap(card, 'Abbrechen');
  await card.getByRole('button', { name: 'Alle 3 Router aktualisieren' }).waitFor();
});

flow('A9 Sicherung anlegen: der Stand steht in „Einfach“', phone, async page => {
  await open(page, 'configmock');
  const card = await fold(page, 'Router-Sicherungen');
  await sees(card, /7 von 8 Routern sind gesichert/);
});

flow('A9 Sicherung anlegen: alle auf einmal in „Einfach“, einer klappt nicht', phone, async page => {
  await open(page, 'configmock');
  await tap(page, 'Router sichern');
  await tap(page, 'Alle Router jetzt sichern');
  const result = page.locator('.backups-now');
  // one router of the example lacks the right: the page names it and offers to repeat only that one
  await sees(result, /^! 7 von 8 Routern neu gesichert/, /^AP Garten: \S/, 'Die fehlenden noch einmal sichern');
});

flow('A9 Sicherung anlegen: von Hand in „Experte“ sichern', { ...phone, view: 'expert' }, async page => {
  await open(page, 'configmock');
  await tab(page, 'Konfiguration');
  await tap(page, 'Gateway');
  await page.getByPlaceholder('z. B. vor dem Firmware-Update').fill('Vor dem Umbau');
  await tap(page, 'Jetzt sichern');
  await sees(page, 'Vor dem Umbau');
});

flow('A10 Fehlermeldung verstehen: kurzer Aussetzer behält den letzten Stand', phone, async page => {
  let asked = 0;
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': () => (asked++ === 0 ? SNAPSHOT : { status: 500, body: {} }) });
  await page.clock.runFor(1_000);
  await page.locator('.simple-tile').first().waitFor();
  await page.clock.runFor(31_000);
  await sees(page, /letzte[rn] Stand/);
  await page.locator('.simple-tile').first().waitFor();
});

flow('A10 Fehlermeldung verstehen: beim ersten Laden klappt es nicht, dann von selbst', phone, async page => {
  let asked = 0;
  await page.clock.install();
  await openInHa(page, { 'openwrt_topology/snapshot': () => (asked++ === 0 ? { status: 500, body: {} } : SNAPSHOT) });
  await page.clock.runFor(1_000);
  const message = page.getByRole('alert');
  await sees(message, /Dein Netzwerk lässt sich gerade nicht laden/, /Der nächste Versuch läuft von selbst/);
  // the technical words stay folded away
  assert.equal(await message.locator('details[open]').count(), 0);
  assert.doesNotMatch(await message.evaluate(el => [...el.childNodes].filter(n => n.nodeName !== 'DETAILS').map(n => n.textContent).join('')), /HTTP|error|failed/i);
  await page.clock.runFor(31_000);
  await page.locator('.simple-tile').first().waitFor();
});

flow('A10 Fehlermeldung verstehen: abgelaufene Anmeldung', phone, async page => {
  await openInHa(page, { 'openwrt_topology/snapshot': { status: 401, body: {} } });
  await sees(page, /Sitzung abgelaufen/, /Seite neu laden/);
});

flow('A10 Fehlermeldung verstehen: fehlende Erlaubnis', phone, async page => {
  await openInHa(page, { 'openwrt_topology/snapshot': { status: 403, body: {} } }, { admin: false });
  await sees(page, /Nur für Administratoren/, /Ein Administrator/);
});

flow('A11 Nachsehen, was passiert ist: in einem Satz je Ereignis, nie eine rohe Meldung', phone, async page => {
  await open(page, 'logmock');
  const card = await fold(page, 'Was ist passiert?');
  await sees(card, 'Das Internet war weg', 'Der Router meldet einen Fehler', /Hauptrouter ohne Verbindung/);
  assert.doesNotMatch(await card.innerText(), /ath10k|pppd|LCP/);
  await card.getByRole('checkbox', { name: 'Nur Probleme' }).tap();
  await card.getByText(/ausgeschaltet/).waitFor({ state: 'detached' });
  await card.getByRole('searchbox').fill('internet');
  await sees(card, 'Das Internet war weg');
  await card.getByText('Falsches WLAN-Passwort').waitFor({ state: 'detached' });
});

flow('A11 Nachsehen, was passiert ist: ein Teil lässt sich nicht lesen', phone, async page => {
  await open(page, 'logmock=damaged');
  const card = await fold(page, 'Was ist passiert?');
  await sees(card, 'Das Internet war weg', /Hier kann etwas fehlen: .* Betroffene Tage: \d+\.\d+\.\d{4}, \d+\.\d+\.\d{4}\./);
  await card.getByRole('button', { name: 'Heute' }).tap();
  await card.getByText(/Hier kann etwas fehlen/).waitFor({ state: 'detached' });
});
