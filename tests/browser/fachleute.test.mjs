// Zwölf Abläufe für Fachleute, Ansicht „Experte“ am Computer (B11 am Handy).
// Übersicht aller Abläufe: docs/browser-tests.md.
import assert from 'node:assert/strict';
import * as traffic from '../../custom_components/openwrt_router/frontend/topology/src/enterprise/traffic/trafficSamples.mjs';
import { SNAPSHOT, download, fixture, flow, nav, noSideScroll, open, openInHa, sees, tab, tabTo } from './kit.mjs';

const press = (where, name) => where.getByRole('button', { name }).filter({ visible: true }).first().click();
const view = page => page.locator('.topo-view');

flow('B1 VLAN untersuchen: Ports in der Topologie, dann wer wohin darf', {}, async page => {
  await open(page, 'firewallmock');
  await nav(page, 'Topologie');
  await page.getByText(/VLAN: 10 · 20/).first().waitFor();
  await press(page, 'VLAN-Overlay');
  await page.getByRole('button', { name: 'VLAN-Overlay', pressed: true }).waitFor();
  await page.locator('.vlan-mode [data-vlan]').first().waitFor({ state: 'attached' });
  await tab(page, 'Firewall');
  await sees(view(page), 'Wer darf wohin', 'Gäste kommen ins Heimnetz');
  const guest = page.getByRole('switch', { name: 'Gäste dürfen ins Heimnetz' });
  assert.equal(await guest.getAttribute('aria-checked'), 'true');
  // reading comes first: the first change asks for permission and changes nothing
  await guest.click();
  await sees(view(page), 'Darf Home Assistant die Firewall ändern?', /drei Minuten auf Probe/);
  await press(view(page), 'Abbrechen');
  assert.equal(await guest.getAttribute('aria-checked'), 'true');
});

flow('B2 Port-Zuordnung nachvollziehen: Verkabelung mit Herkunft jeder Verbindung', {}, async page => {
  await open(page, 'switchmock=fdb_direct');
  await nav(page, 'Verkabelung');
  const cable = page.getByRole('row').filter({ hasText: 'TL-SG3424' });
  await cable.filter({ hasText: 'Port 1' }).filter({ hasText: 'gemessen' }).waitFor();
  await cable.filter({ hasText: 'Port 2' }).filter({ hasText: 'eingetragen' }).waitFor();
  await cable.filter({ hasText: 'Port ?' }).filter({ hasText: 'vermutet' }).waitFor();
});

flow('B2 Port-Zuordnung nachvollziehen: Gerät am Switch-Port nur mit der Tastatur', {}, async page => {
  await open(page, 'switchmock=fdb_direct');
  const port = page.getByRole('button', { name: 'Port 4 auswählen' }).filter({ visible: true }).first();
  await port.waitFor();
  await tabTo(page, port);
  await page.keyboard.press('Enter');
  await sees(page, /Port 4 · Link · 1 Gbit\/s.*Geräte: nas/);
});

flow('B2 Port-Zuordnung nachvollziehen: ein Gerät aus der Liste nur mit der Tastatur', {}, async page => {
  await open(page);
  await nav(page, 'Clients');
  const row = page.locator('.client-row').first();
  await row.waitFor();
  await tabTo(page, row);
  await page.keyboard.press('Enter');
  await page.locator('.detail-panel').filter({ visible: true }).waitFor();
  await page.keyboard.press('Escape');
  await page.locator('.detail-panel').filter({ visible: true }).waitFor({ state: 'hidden' });
  // the focus is back in the row it came from
  assert.ok(await row.evaluate(el => el.getRootNode().activeElement === el));
});

flow('B3 Roaming analysieren: Prüfung je WLAN mit Befund und Stationen', {}, async page => {
  await open(page, 'tune=auto');
  await tab(page, 'WLAN-Abstimmung');
  await sees(view(page), 'Roaming-Prüfung je WLAN', 'WLAN „Zuhause“', /Schneller Wechsel \(802\.11r\) fehlt auf einem Teil der Stationen/, /Client-Steuerung antwortet auf 1 von 6 WLAN-Routern/);
});

flow('B3 WLAN-Abstimmung mit der Tastatur: die Frage nimmt den Fokus, Escape bricht ab, der Fokus kehrt zurück', {}, async page => {
  await open(page, 'tune=auto');
  await tab(page, 'WLAN-Abstimmung');
  for (const [opener, label, go] of [
    [/Nachbar-WLANs suchen/, 'Suche bestätigen', 'Jetzt suchen'],
    [/Automatische Kanalwahl einschalten/, 'Einschalten bestätigen', 'Einschalten'],
  ]) {
    const button = view(page).getByRole('button', { name: opener });
    await button.focus();
    await page.keyboard.press('Enter');
    const box = view(page).getByRole('alertdialog', { name: label });
    await box.waitFor();
    // the focus is inside the question, on the button that changes nothing
    assert.equal(await box.evaluate(el => el.getRootNode().activeElement?.textContent), 'Abbrechen');
    await page.keyboard.press('Escape');
    await box.waitFor({ state: 'hidden' });
    assert.ok(await button.evaluate(el => el.getRootNode().activeElement === el), `${label}: Fokus wieder am Knopf`);
    // nothing was started: the button that would do it is gone, the opener is back
    assert.equal(await view(page).getByRole('button', { name: go, exact: true }).count(), 0);
  }
});

const TRAFFIC = {
  'openwrt_topology/snapshot': SNAPSHOT,
  'openwrt_topology/traffic/overview': traffic.overviewReady(),
  'openwrt_topology/traffic/talkers': traffic.talkers(),
  'openwrt_topology/traffic/points': traffic.points(),
  'openwrt_topology/traffic/series': traffic.seriesDays(),
  'openwrt_topology/traffic/clients': traffic.clients(),
  'openwrt_topology/traffic/anomalies': traffic.anomalies(),
  'openwrt_topology/traffic/capacity': traffic.capacity(),
};

const anonymous = async page => {
  const text = await view(page).innerText();
  for (const planted of traffic.PLANTED) assert.ok(!text.includes(planted), `${planted} darf nicht zu sehen sein`);
};

flow('B4 Traffic-Spitzen untersuchen: Übersicht, Verursacher, Verlauf', {}, async page => {
  await openInHa(page, TRAFFIC);
  await tab(page, 'Traffic Analytics');
  await sees(view(page), 'WAN jetzt', /Download Spitze/, '95,0 Mbit/s', /Hardware-Offload unbekannt/);
  await anonymous(page);
  await press(view(page), 'Top Talkers');
  await sees(view(page), /Client c0ffee/, /3,5 GB/);
  await anonymous(page);
  await view(page).getByRole('button', { name: 'Verlauf', exact: true }).click();
  await view(page).getByLabel('Zeitraum').selectOption('30d');
  // the gap of one day is a gap in the line, never a zero
  await view(page).getByRole('img', { name: /4 von 5 Intervallen mit Wert/ }).first().waitFor();
  await anonymous(page);
});

flow('B5 DNS- oder Gateway-Fehler finden: Kette, Ursache, Einzelheiten', {}, async page => {
  await open(page, 'diagmock');
  await tab(page, 'Netzwerkdiagnose');
  await sees(view(page), 'Diagnosekette', 'Problem an der WAN-Verbindung', 'Ursache: bestätigt', 'WAN-Verbindung und Anbieter prüfen.');
  await page.getByLabel('Einzelheiten zu Router bbbbbb').click();
  await sees(view(page), 'Was gemessen wurde', 'Standardroute vorhanden', 'Nicht gemessen');
});

flow('B6 Einstellungen vergleichen: zwei Router, dann eine Änderung am Router', {}, async page => {
  await open(page, 'configmock');
  await tab(page, 'Konfiguration');
  await press(view(page), 'Vergleichen');
  await sees(view(page), '7 auffällige Unterschiede.');
  await view(page).locator('summary').filter({ hasText: 'SSH-Zugang' }).click();
  await press(view(page), 'Ansehen');
  await sees(view(page), '7 Einstellungen geändert · 1 kritisch · 1 von dir');
  await press(view(page), 'Unterschiede ansehen');
  await page.getByText('PasswordAuth').or(page.getByText(/firewall|dropbear|network/i)).filter({ visible: true }).first().waitFor();
});

flow('B6 Verschlüsselung einrichten mit der Tastatur: Escape schließt nur, solange nichts getippt ist', {}, async page => {
  await open(page, 'configmock');
  await tab(page, 'Konfiguration');
  const opener = view(page).getByRole('button', { name: /Verschlüsselung einrichten/ });
  const box = page.getByRole('dialog', { name: 'Archive verschlüsseln' });
  await opener.focus();
  await page.keyboard.press('Enter');
  await box.waitFor();
  assert.ok(await box.evaluate(el => el.contains(el.getRootNode().activeElement)), 'Fokus im Dialog');
  await page.keyboard.press('Escape');
  await box.waitFor({ state: 'hidden' });
  await page.waitForFunction(el => el.getRootNode().activeElement === el, await opener.elementHandle(), { timeout: 2_000 }).catch(() => {});
  assert.ok(await opener.evaluate(el => el.getRootNode().activeElement === el), 'Fokus wieder am Knopf');
  // once something is typed, Escape must not lose it
  await page.keyboard.press('Enter');
  await box.waitFor();
  await box.locator('input').first().fill('x');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(300);
  assert.ok(await box.isVisible(), 'getippt: Escape schließt nicht');
  assert.equal(await box.locator('input').first().inputValue(), 'x');
});

const TM = 'openwrt_router/enterprise/timemachine/';
const timeline = fixture('enterprise/timemachine/tmFixture.json');
const states = fixture('enterprise/timemachine/tmFixtureState.json');
const PAST = {
  'openwrt_topology/snapshot': SNAPSHOT,
  [`${TM}timeline`]: timeline.admin,
  [`${TM}export`]: timeline.admin,
  [`${TM}state`]: states.state,
  [`${TM}compare`]: states.compare,
};

flow('B7 Vorfall nachstellen: Zeitleiste, Zustand, Vergleich', {}, async page => {
  await openInHa(page, PAST);
  await tab(page, 'Protokoll');
  await press(view(page), 'Zeitreise');
  await sees(view(page), 'Vorfall eröffnet: WAN-Verbindung ausgefallen', '21 von 21 Marken');
  await press(view(page), 'Zustand');
  await sees(view(page), /^Zustand am/, 'nicht erreichbar');
  await view(page).getByRole('button', { name: 'Vergleich', exact: true }).click();
  await sees(view(page), '4 Merkmale haben sich geändert.', /Kanal 36/, /Kanal 44/);
});

flow('B8 Sicherheitsvorfall untersuchen: Bewertung, Belege, Status', {}, async page => {
  await open(page, 'securitymock');
  await tab(page, 'Security Center');
  await sees(view(page), '78 / 100', 'Abdeckung der Datenquellen');
  await view(page).getByRole('button', { name: 'Details' }).nth(1).click();
  await sees(view(page), 'Belege', 'Fehlgeschlagene Anmeldungen: 9', /Die Quelle sind Logzeilen/);
  await press(view(page), 'Bestätigt');
  await press(view(page), '„Bestätigt“ setzen');
  await sees(view(page), /Der Hinweis wurde von einer Person geprüft/);
  const status = page.getByRole('group', { name: 'Status ändern', exact: true });
  assert.equal(await status.getByRole('button', { name: 'Bestätigt' }).getAttribute('aria-pressed'), 'true');
});

flow('B9 Plan der Selbstheilung prüfen: solange gesperrt, nur Anzeige', {}, async page => {
  await open(page, 'selfhealingmock');
  await tab(page, 'Self-Healing');
  await page.getByRole('button', { name: 'Details anzeigen' }).first().click();
  await page.getByRole('button', { name: 'Details schließen' }).waitFor();
  await sees(view(page), /^Reparaturen sind in dieser Version noch nicht freigeschaltet/);
  assert.equal(await page.locator('.sh-action').count(), 0);
});

flow('B9 Plan der Selbstheilung prüfen: vor der Vorabprüfung gibt es keine Freigabe', {}, async page => {
  // example of an opened latch; the shipped one stays closed (heal_engine)
  await open(page, 'selfhealingmock=released-preflight');
  await tab(page, 'Self-Healing');
  const record = page.locator('.sh-row').filter({ hasText: 'Vorgeschlagen' });
  await press(record, 'Details anzeigen');
  await sees(view(page), 'Was würde blockieren', /Rollback/);
  const approve = page.getByRole('button', { name: /^Freigeben/ });
  assert.equal(await approve.count(), 0);
  await press(view(page), 'Vorabprüfung starten …');
  const ask = page.getByRole('dialog');
  await sees(ask, /Am Router ändert sich dabei nichts/);
  await press(ask, 'Prüfung starten');
  // the first check is refused: a visible reason, and still nothing to approve
  await sees(view(page), /^Abgelehnt: Es liegt noch keine aktuelle Messung der Netzwerkdiagnose vor/);
  assert.equal(await approve.count(), 0);
});

flow('B10 Diagnose exportieren: Internet-Protokoll als Tabelle', {}, async page => {
  await open(page);
  await page.getByRole('button', { name: /^Alarme/ }).first().click();
  const file = await download(page, () => press(page, 'Als Tabelle (CSV)'));
  assert.match(file.name, /\.csv$/);
  assert.ok(file.text.split('\n').length > 2);
  assert.doesNotMatch(file.text, /([0-9a-f]{2}:){5}[0-9a-f]{2}/i, 'keine Geräteadresse in der Datei');
});

flow('B10 Diagnose exportieren: Zeitreise fragt nach und speichert, was zu sehen ist', {}, async page => {
  await openInHa(page, PAST);
  await tab(page, 'Protokoll');
  await press(view(page), 'Zeitreise');
  await press(view(page), 'Exportieren');
  const file = await download(page, () => view(page).getByRole('button', { name: /speichern|herunterladen|exportieren/i }).last().click());
  assert.equal(JSON.parse(file.text).marks.length, 21);
});

/** The lines of a table for a spreadsheet; the names in it hold no semicolon and no line break. */
const table = text => {
  assert.ok(text.startsWith('\uFEFF'), 'ohne BOM zeigt Excel Umlaute falsch');
  return text.slice(1).trim().split('\r\n').map(line => line.split(';'));
};

flow('B10 Diagnose exportieren: Clients gefiltert und sortiert als Tabelle', {}, async page => {
  await open(page);
  await nav(page, 'Clients');
  await press(page, '5 GHz');
  await page.getByLabel('Sortieren nach').selectOption({ label: 'Nach Signal' });
  const saved = async () => {
    const file = await download(page, () => press(page, 'Als Tabelle speichern (CSV)'));
    assert.match(file.name, /clients.*\.csv$/);
    const [head, ...rows] = table(file.text);
    assert.ok(rows.length > 1);
    assert.equal(rows.length, await page.locator('.client-row').count(), 'die Datei hat die Zeilen der Liste');
    assert.ok(rows.every(r => r[head.indexOf('Band')].startsWith('5')), 'nur das gewählte Band');
    return rows.map(r => r[head.indexOf('Signal (dBm)')]).filter(Boolean).map(Number);
  };
  const first = await saved();
  assert.ok(new Set(first).size > 1);
  const up = [...first].sort((a, b) => a - b);
  const down = [...up].reverse();
  const descending = first[0] === down[0];
  assert.deepEqual(first, descending ? down : up);
  await press(page, /sortiert, umdrehen$/);
  assert.deepEqual(await saved(), descending ? up : down);
});

flow('B10 Diagnose exportieren: Geräte und Alarme als Tabelle', {}, async page => {
  await open(page);
  await nav(page, 'Geräte');
  const devices = table((await download(page, () => press(page, 'Als Tabelle speichern (CSV)'))).text);
  assert.equal(devices.length - 1, await page.locator('.device-row').count());
  await page.getByRole('button', { name: /^Alarme/ }).first().click();
  const alerts = table((await download(page, () => press(page, 'Als Tabelle speichern (CSV)'))).text);
  assert.deepEqual(alerts[0], ['Stufe', 'Gerät', 'IP-Adresse', 'Meldung']);
  assert.ok(alerts.length > 1);
});

flow('B11 „Experte“ am Handy: Filter und Fußleiste aufklappen', { phone: true, view: 'expert' }, async page => {
  await open(page);
  await nav(page, 'Clients');
  const band = page.getByRole('button', { name: '5 GHz', exact: true });
  await page.getByLabel('Clients suchen').waitFor();
  assert.equal(await band.isVisible(), false);
  const all = await page.locator('.client-row').count();
  await press(page, /^Filter/);
  await band.click();
  await press(page, /^Filter · 1 aktiv/);
  await band.waitFor({ state: 'hidden' });
  // folded away, the filter still counts
  const some = await page.locator('.client-row').count();
  assert.ok(some > 0 && some < all);
  await noSideScroll(page);
  const talkers = page.getByText('Top Talker').first();
  assert.equal(await talkers.isVisible(), false);
  await page.locator('.global-footer__toggle').click();
  await talkers.waitFor();
});

flow('B12 Protokoll durchsuchen: suchen, filtern, Zeile aufklappen, als Tabelle speichern', {}, async page => {
  await open(page, 'logmock');
  await tab(page, 'Protokoll');
  const rows = page.locator('.log-row');
  await sees(view(page), '9 Einträge', 'Das Internet war weg', 'Firewall hat Pakete abgewiesen', /214-mal/);
  // a word of the title and the name of a router, although the server knows only codes
  await page.getByRole('searchbox').fill('passwort keller');
  await sees(view(page), '1 Eintrag', 'Falsches WLAN-Passwort');
  assert.equal(await rows.count(), 1);
  await page.getByRole('searchbox').fill('');
  await sees(view(page), '9 Einträge');
  await page.getByLabel('Stufe').selectOption({ label: 'Nur kritisch' });
  await sees(view(page), '2 Einträge');
  await rows.first().locator('summary').click();
  await sees(rows.first(), 'Hauptrouter ohne Verbindung zum Anbieter');
  const file = await download(page, () => press(view(page), 'CSV'));
  assert.equal(table(file.text).length, 3, 'Kopfzeile und die zwei Zeilen der Liste');
});

flow('B12 Protokoll durchsuchen: Aufzeichnung ist ab Werk aus und lässt sich einschalten', {}, async page => {
  await open(page, 'logmock=off');
  await tab(page, 'Protokoll');
  const keep = page.getByRole('switch', { name: 'Router-Meldungen aufheben' });
  assert.equal(await keep.getAttribute('aria-checked'), 'false');
  for (const name of ['Auch Kommen und Gehen der Geräte', 'KI darf mitlesen']) {
    assert.equal(await page.getByRole('switch', { name }).getAttribute('aria-checked'), 'false');
  }
  await keep.click();
  await page.getByRole('switch', { name: 'Router-Meldungen aufheben', checked: true }).waitFor();
});

flow('B12 Protokoll durchsuchen: ein Schalter, der sich nicht speichern lässt, wird nie als erledigt gezeigt', {}, async page => {
  await open(page, 'logmock=full');
  await tab(page, 'Protokoll');
  // Ausschalten gilt sofort, und die Seite sagt, was ein Neustart daraus machen kann.
  await page.getByRole('switch', { name: 'KI darf mitlesen', checked: true }).click();
  await page.getByRole('switch', { name: 'KI darf mitlesen', checked: false }).waitFor();
  await sees(view(page), /Jetzt ausgeschaltet, aber nicht gespeichert\. Nach einem Neustart von Home Assistant kann es wieder an sein\./,
    /Jetzt aus, aber nicht sicher gespeichert: KI darf mitlesen\./);
  // Einschalten ohne Speichern findet nicht statt.
  await page.getByRole('switch', { name: 'Auch Kommen und Gehen der Geräte', checked: false }).click();
  await sees(view(page), /Nicht eingeschaltet: Home Assistant konnte die Einstellung nicht speichern/);
  assert.equal(await page.getByRole('switch', { name: 'Auch Kommen und Gehen der Geräte' }).getAttribute('aria-checked'), 'false');
  await sees(view(page), /Jetzt aus, aber nicht sicher gespeichert: KI darf mitlesen\./);
  // Lässt sich nicht einmal nachsehen, was gespeichert ist, heißt es nicht „bleibt aus“.
  const keep = checked => page.getByRole('switch', { name: 'Router-Meldungen aufheben', checked });
  await keep(true).click();
  await keep(false).click();
  await sees(view(page), /Nicht eingeschaltet, aber unklar gespeichert: Nach einem Neustart von Home Assistant kann es trotzdem an sein\./,
    /Jetzt aus, aber nicht sicher gespeichert: KI darf mitlesen, Router-Meldungen aufheben\./);
  await keep(false).waitFor();
});

flow('B12 Protokoll durchsuchen: nach verlorenen Einstellungen behauptet „Gerät löschen“ nicht mehr, als es weiß', {}, async page => {
  await open(page, 'logmock=lost');
  await tab(page, 'Protokoll');
  await sees(view(page), /Einträge bis zum 20\.12\.2026 lassen sich keinem Gerät mehr zuordnen/);
  await page.getByPlaceholder('MAC-Adresse').fill('02:00:00:00:00:01');
  await press(view(page), 'Gerät löschen');
  await sees(view(page), /Kein Eintrag gefunden\. Ob ältere Einträge zu diesem Gerät gehören, lässt sich nicht mehr prüfen\./);
});

flow('B12 Protokoll durchsuchen: ein Tag, der sich nicht ganz lesen lässt, steht über der Liste', {}, async page => {
  await open(page, 'logmock=damaged');
  await tab(page, 'Protokoll');
  const note = view(page).getByRole('note').filter({ hasText: 'Nicht vollständig' });
  // Der letzte Tag ist heil, erst der längere Zeitraum reicht bis zu den beschädigten.
  await sees(view(page), '9 Einträge');
  assert.equal(await note.count(), 0);
  await page.getByLabel('Zeitraum').selectOption({ label: '7 Tage' });
  await sees(note, /Liste und Zahlen enthalten nur den lesbaren Teil\. Betroffene Tage \(Weltzeit, UTC\): \d+\.\d+\.\d{4}, \d+\.\d+\.\d{4}\./);
  await sees(view(page), '12 Einträge, es gibt noch ältere');
  // „Ältere laden“ ist etwas anderes: danach ist die Liste zu Ende, der Hinweis bleibt.
  await press(view(page), 'Ältere laden');
  await sees(view(page), '15 Einträge');
  assert.equal(await page.getByRole('button', { name: 'Ältere laden' }).count(), 0);
  await sees(note, /Nicht vollständig/);
  // Nichts gefunden heißt dann nicht, dass nichts war.
  await page.getByRole('searchbox').fill('gibtesnicht');
  await sees(view(page), /Nichts gefunden/);
  await sees(note, /Nicht vollständig/);
  // Eine Art, die nicht aus diesen Dateien kommt, ist vollständig.
  await page.getByRole('searchbox').fill('');
  await page.getByLabel('Art der Meldung').selectOption({ label: 'Änderungen' });
  await note.waitFor({ state: 'detached' });
});

flow('B12 Protokoll durchsuchen: ohne Administrator nur die Zeitreise', {}, async page => {
  await openInHa(page, PAST, { admin: false });
  await tab(page, 'Protokoll');
  await sees(view(page), '21 von 21 Marken');
  assert.equal(await page.getByRole('button', { name: 'Meldungen', exact: true }).count(), 0);
});
