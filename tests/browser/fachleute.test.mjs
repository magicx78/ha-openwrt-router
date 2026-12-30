// Zehn Abläufe für Fachleute, Ansicht „Experte“ am Computer.
// Übersicht aller Abläufe: docs/browser-tests.md.
import assert from 'node:assert/strict';
import * as traffic from '../../custom_components/openwrt_router/frontend/topology/src/enterprise/traffic/trafficSamples.mjs';
import { SNAPSHOT, download, fixture, flow, nav, open, openInHa, sees, tab, tabTo } from './kit.mjs';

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

flow('B3 Roaming analysieren: Prüfung je WLAN mit Befund und Stationen', {}, async page => {
  await open(page, 'tune=auto');
  await tab(page, 'WLAN-Abstimmung');
  await sees(view(page), 'Roaming-Prüfung je WLAN', 'WLAN „Zuhause“', /Schneller Wechsel \(802\.11r\) fehlt auf einem Teil der Stationen/, /Client-Steuerung antwortet auf 1 von 6 WLAN-Routern/);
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
  await tab(page, 'Zeitreise');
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
  await tab(page, 'Zeitreise');
  await press(view(page), 'Exportieren');
  const file = await download(page, () => view(page).getByRole('button', { name: /speichern|herunterladen|exportieren/i }).last().click());
  assert.equal(JSON.parse(file.text).marks.length, 21);
});
