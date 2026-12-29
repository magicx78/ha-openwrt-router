// Tests of the pure Security Center logic (node:test, no dependencies).
// Node 24 strips the TypeScript types of the imported .ts files itself.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  DEFAULT_FILTERS,
  DETECTION_LABEL,
  STATUS_CONFIRM,
  SecurityApiError,
  TIMELINE_KIND_LABEL,
  buildSettingsUpdate,
  coverageFleetText,
  detectionGapLines,
  detectionNotes,
  detectorSource,
  devicesObserved,
  draftFromSettings,
  errorInfo,
  factorText,
  filtersAreDefault,
  flaggedDeviceCount,
  fleetText,
  formatRelativeTs,
  formatTs,
  incidentCounts,
  isLogSource,
  isRealMac,
  limitLines,
  notReadyText,
  parseDetectionsView,
  parseIncidentDetail,
  parseOverview,
  parseSettingsView,
  portError,
  rateLimitedText,
  reasonText,
  routerIds,
  sanitizeName,
  scoreReasonText,
  scoreView,
  shortId,
  sortDevices,
  statusStep,
  toOverviewFilters,
  unknownDeviceCount,
} from './securityLogic.ts';

const here = dirname(fileURLToPath(import.meta.url));

// ── Parsers: unknown stays unknown ───────────────────────────────────────

test('an empty or wrong answer parses to unknown values, never to 0 or healthy', () => {
  for (const bad of [null, undefined, 'x', 7, [], {}]) {
    const o = parseOverview(bad);
    assert.equal(o.enabled, false);
    assert.equal(o.active, false);
    assert.equal(o.score.score, null);
    assert.equal(o.score.coverage, null);
    assert.equal(o.coverage.value, null);
    assert.deepEqual(o.deviceCounts, { known: null, new: null, unrecognized: null, suspicious: null, quarantined: null });
    assert.equal(o.subnetZones, null);
    assert.deepEqual(o.incidents, []);
  }
});

test('score null / NaN / string is no rating; a number is kept', () => {
  assert.equal(parseOverview({ score: { score: null } }).score.score, null);
  assert.equal(parseOverview({ score: { score: 'high' } }).score.score, null);
  assert.equal(parseOverview({ score: { score: Number.NaN } }).score.score, null);
  assert.equal(parseOverview({ score: { score: 81 } }).score.score, 81);
});

test('a factor that is not assessable never carries a deduction, even if the server sends one', () => {
  const o = parseOverview({ score: { score: 70, factors: [
    { id: 'network_activity', assessable: false, deduction: 0, weight: 15, missing: ['security.center.firewall_log'] },
    { id: 'active_incidents', assessable: true, deduction: 4, weight: 40, partial: true, limitations: ['capacity'] },
    { assessable: true },
  ] } });
  assert.equal(o.score.factors.length, 2);
  assert.equal(o.score.factors[0].deduction, null);
  assert.deepEqual(factorText(o.score.factors[0]), { text: 'nicht bewertbar', tone: 'muted' });
  assert.equal(factorText(o.score.factors[1]).text, '−4 von 40 Punkte');
});

test('a zero deduction is "kein Abzug" only when assessable; partial is not shown as plain clean', () => {
  const ok = { id: 'a', assessable: true, deduction: 0, weight: 5, partial: false, limitations: [], missing: [] };
  assert.deepEqual(factorText(ok), { text: 'kein Abzug', tone: 'ok' });
  const partial = { ...ok, partial: true };
  assert.equal(factorText(partial).tone, 'info');
  assert.match(factorText(partial).text, /eingeschränkt/);
  assert.equal(factorText({ ...ok, deduction: null }).tone, 'muted');
});

test('incidents: id is required, lists are strings only, masked fields stay as sent', () => {
  const o = parseOverview({
    incidents: [
      { id: 'sec_1', title: '<img src=x onerror=alert(1)>', severity: 'critical', status: 'open', evidence: ['a=1', 5, null, 'b=2'],
        client_ref: 'cli_abc', has_client: true, linked_incident_ids: ['inc_1', 3], count: 'many' },
      { title: 'no id' },
      'junk',
    ],
  });
  assert.equal(o.incidents.length, 1);
  const i = o.incidents[0];
  assert.equal(i.title, '<img src=x onerror=alert(1)>'); // kept as plain text, rendered as a text node
  assert.deepEqual(i.evidence, ['a=1', 'b=2']);
  assert.deepEqual(i.linkedIncidentIds, ['inc_1']);
  assert.equal(i.count, null);
  assert.equal(i.client, null);
  assert.equal(i.clientRef, 'cli_abc');
});

test('devices: name_set survives for non-admins, observed only false when explicitly false', () => {
  const o = parseOverview({ devices: [
    { mac: 'cli_x1', ip: 'ipa_x1', hostname: 'hst_x1', name: null, name_set: true, state: 'known', observed: false },
    { mac: 'cli_x2', state: 'bogus' },
    { mac: '02:00:00:00:00:09' },
  ] });
  assert.equal(o.devices[0].nameSet, true);
  assert.equal(o.devices[0].observed, false);
  assert.equal(o.devices[1].observed, true);
  assert.equal(o.devices[1].state, 'bogus');
  assert.equal(o.devices[2].state, null);
});

test('detections: reason tokens are split, flags are strict booleans', () => {
  const v = parseDetectionsView({
    detections: [
      { id: 'fw_blocked', availability: 'limited', reason: 'capacity,dest_zone_unknown', missing: ['security.center.firewall_log'], limitations: ['capacity'], learning: 'yes', format_unconfirmed: true },
      { availability: 'available' },
    ],
    sources: { rtr_a: { 'config.drift': { source: 'config.drift', availability: 'available', reason: 'ok', last_ok: 5 }, junk: 3 } },
    log_path: { setting: 'syslog', status: [{ source: 'security.center.firewall_log', availability: 'not_available', reason: 'port_in_use' }], receiver: { listening: false, reason: 'port_in_use', port: 5514, senders: 0 } },
  });
  assert.equal(v.detections.length, 1);
  assert.deepEqual(v.detections[0].reason, ['capacity', 'dest_zone_unknown']);
  assert.equal(v.detections[0].learning, false);
  assert.equal(v.detections[0].formatUnconfirmed, true);
  assert.deepEqual(Object.keys(v.sources), ['rtr_a']);
  assert.equal(v.sources.rtr_a.length, 1);
  assert.equal(v.logPath.receiver.listening, false);
  assert.equal(parseDetectionsView(null).detections.length, 0);
});

test('settings view: counts of maps, can_edit strict, unknown receiver stays null', () => {
  const v = parseSettingsView({ settings: { enabled: true, log_path: 'off', syslog_port: 5514, thresholds: { dns_rate: 50 }, subnet_zones: {} }, subnet_zone_count: 3, active: true, can_edit: true });
  assert.equal(v.settings.thresholdCount, 1);
  assert.equal(v.settings.zoneCount, 0);
  assert.equal(v.subnetZoneCount, 3);
  assert.equal(v.canEdit, true);
  assert.equal(v.receiver, null);
  const bad = parseSettingsView({ settings: { enabled: 'true', syslog_port: '5514' }, can_edit: 'yes' });
  assert.equal(bad.settings.enabled, false);
  assert.equal(bad.settings.syslogPort, null);
  assert.equal(bad.canEdit, false);
});

test('incident detail needs an incident; an answer without one is null', () => {
  assert.equal(parseIncidentDetail({ admin_view: true }), null);
  const d = parseIncidentDetail({ admin_view: true, incident: { id: 'sec_9' }, timeline: [{ ts: 5, text: 't' }], now: 10 });
  assert.equal(d.incident.id, 'sec_9');
  assert.equal(d.timeline.length, 1);
});

// ── Score / counts / availability views ──────────────────────────────────

test('a null score is "Keine Bewertung möglich" in the unknown tone, never a number or green', () => {
  const v = scoreView({ score: null, coverage: 0, cap: 0, reason: null, factors: [], routers: 0 });
  assert.equal(v.known, false);
  assert.equal(v.value, null);
  assert.equal(v.tone, 'muted');
  assert.equal(v.headline, 'Keine Bewertung möglich');
  assert.match(v.note, /nicht, dass alles in Ordnung ist/);
});

test('a known score is green only with full coverage; capped scores stay neutral and say why', () => {
  const full = scoreView({ score: 95, coverage: 100, cap: 100, reason: 'complete', factors: [], routers: 1 });
  assert.equal(full.tone, 'ok');
  assert.equal(full.note, null);
  const partial = scoreView({ score: 79, coverage: 57, cap: 79, reason: null, factors: [], routers: 1 });
  assert.equal(partial.tone, 'info');
  assert.match(partial.note, /Höchstens 79 von 100/);
  assert.equal(scoreView({ score: 60, coverage: 57, cap: 79, reason: null, factors: [], routers: 1 }).tone, 'warn');
  assert.equal(scoreView({ score: 60, coverage: 100, cap: 100, reason: null, factors: [], routers: 1 }).tone, 'warn');
  assert.equal(scoreView({ score: 30, coverage: 100, cap: 100, reason: null, factors: [], routers: 1 }).tone, 'critical');
  // coverage unknown + score present: never green
  assert.notEqual(scoreView({ score: 99, coverage: null, cap: null, reason: null, factors: [], routers: null }).tone, 'ok');
});

test('the backend reason strings map to German; unknown ones to nothing', () => {
  assert.match(scoreReasonText('capped at 79: partial coverage'), /Auf 79 begrenzt: nicht alle/);
  assert.match(scoreReasonText('capped at 96: partial coverage', true), /Auf 96 begrenzt: Alle Datenquellen liefern/);
  assert.match(scoreReasonText('capped at 99: a factor is not assessable'), /nicht bewertbar/);
  assert.match(scoreReasonText('unknown: no usable data source'), /Keine nutzbare Datenquelle/);
  assert.match(scoreReasonText('complete'), /Alle erwarteten/);
  assert.equal(scoreReasonText('something new'), null);
  assert.equal(scoreReasonText(null), null);
});

test('incident counts: resolved ones do not count, an unknown status stays visible', () => {
  const mk = (status, severity) => ({ id: `sec_${status}${severity}`, status, severity });
  const c = incidentCounts([mk('open', 'critical'), mk('confirmed', 'critical'), mk('resolved', 'critical'), mk(null, 'warning'), mk('open', 'info')]);
  assert.deepEqual(c, { active: 4, critical: 2 });
});

test('device counts: unknown stays unknown; the sum covers every state that is not "known"', () => {
  assert.equal(unknownDeviceCount({ known: null, new: null, unrecognized: null, suspicious: null, quarantined: null }), null);
  assert.equal(unknownDeviceCount({ known: 5, new: 1, unrecognized: 2, suspicious: 1, quarantined: 0 }), 4);
  assert.equal(flaggedDeviceCount({ known: 5, new: 1, unrecognized: 2, suspicious: 1, quarantined: 1 }), 2);
  assert.equal(flaggedDeviceCount({ known: 1, new: 0, unrecognized: 0, suspicious: null, quarantined: null }), null);
});

test('the device list counts as observed only while a device source is available', () => {
  assert.equal(devicesObserved({ value: 50, available: ['data.hostapd_clients'], stale: [], missing: [] }), true);
  assert.equal(devicesObserved({ value: 50, available: [], stale: ['data.hostapd_clients'], missing: [] }), false);
  assert.equal(devicesObserved({ value: null, available: [], stale: [], missing: [] }), false);
});

test('detection notes say limited, learning and "Format unbestätigt" in German', () => {
  const notes = detectionNotes({ id: 'fw_blocked', availability: 'limited', reason: [], missing: [], limitations: ['capacity', 'strange_token'], learning: true, formatUnconfirmed: true });
  assert.equal(notes.length, 4);
  assert.match(notes[0], /Speichergrenze/);
  assert.equal(notes[1], 'strange_token'); // unknown token shown as itself
  assert.match(notes[2], /gelernt/);
  assert.match(notes[3], /Format unbestätigt/);
  assert.deepEqual(detectionNotes({ id: 'x', availability: 'available', reason: [], missing: [], limitations: [], learning: false, formatUnconfirmed: false }), []);
});

test('reason tokens: known ones are German, unknown ones are shown as themselves', () => {
  assert.equal(reasonText(['no_data_yet', 'port_in_use']), 'noch keine Daten empfangen; Port ist belegt');
  assert.equal(reasonText(['brand_new']), 'brand_new');
});

test('detector -> data source is derived by prefix; log sources are marked forgeable', () => {
  assert.equal(detectorSource('wifi_auth_repeat'), 'security.center.wifi_events');
  assert.equal(detectorSource('fw_blocked'), 'security.center.firewall_log');
  assert.equal(detectorSource('dns_rate'), 'security.center.dns_query_log');
  assert.equal(detectorSource('vlan_segmentation_drift'), 'config.drift');
  assert.equal(detectorSource('other'), null);
  assert.equal(isLogSource('security.center.firewall_log'), true);
  assert.equal(isLogSource('config.drift'), false);
  assert.equal(isLogSource(null), false);
});

test('every detection title of the backend has a German label here (drift guard)', () => {
  const py = join(here, '..', '..', '..', '..', 'security_center.py');
  if (!existsSync(py)) return; // not run from inside the repo
  const src = readFileSync(py, 'utf8');
  const block = /TITLES: Mapping\[str, str\] = \{([\s\S]*?)\n\}/.exec(src);
  assert.ok(block, 'TITLES block found');
  const keys = [...block[1].matchAll(/"([a-z_]+)":/g)].map(m => m[1]);
  assert.ok(keys.length >= 10);
  for (const k of keys) assert.ok(DETECTION_LABEL[k], `label for ${k}`);
});

// ── Errors ───────────────────────────────────────────────────────────────

test('errors map from status and code; the server message is never used', () => {
  const info = s => errorInfo(new SecurityApiError(s, 'x'));
  assert.equal(info(403).kind, 'forbidden');
  assert.equal(info(409).kind, 'disabled');
  assert.equal(info(410).kind, 'gone');
  assert.equal(info(410).retry, true);
  assert.equal(info(413).kind, 'too_large');
  assert.equal(info(503).kind, 'unavailable');
  assert.equal(info(404).kind, 'not_found');
  assert.equal(info(400).kind, 'invalid');
  assert.equal(info(401).kind, 'session');
  assert.equal(info(500).kind, 'other');
  assert.equal(info(500).retry, true);
  assert.match(errorInfo(new SecurityApiError(503, 'no_core')).message, /Enterprise Core/);
  assert.match(errorInfo(new SecurityApiError(404, 'unknown_incident')).message, /nicht mehr vorhanden/);
  assert.equal(errorInfo(new SecurityApiError(null, 'not_connected')).kind, 'other');
  assert.equal(errorInfo(new TypeError('Failed to fetch')).kind, 'network');
  assert.equal(errorInfo(new Error('<script>x</script>')).kind, 'other');
  assert.doesNotMatch(errorInfo(new Error('<script>x</script>')).message, /script/);
});

// ── Devices and names ────────────────────────────────────────────────────

test('only a real MAC is writable; pseudonyms and the mask are not', () => {
  assert.equal(isRealMac('02:00:00:00:00:01'), true);
  assert.equal(isRealMac('02:00:00:00:00:0G'), false);
  assert.equal(isRealMac('cli_abc123'), false);
  assert.equal(isRealMac('***'), false);
  assert.equal(isRealMac(null), false);
});

test('names: trimmed, 1 to 64 characters, no control characters', () => {
  assert.equal(sanitizeName('  Telefon  '), 'Telefon');
  assert.equal(sanitizeName(''), null);
  assert.equal(sanitizeName('   '), null);
  assert.equal(sanitizeName('a'.repeat(64)), 'a'.repeat(64));
  assert.equal(sanitizeName('a'.repeat(65)), null);
  assert.equal(sanitizeName('bad\u0007name'), null);
  assert.equal(sanitizeName('line\nbreak'), null);
});

test('devices sort by trust (indicators first), then by last seen; unknown states last', () => {
  const mk = (mac, state, lastSeen) => ({ mac, state, lastSeen });
  const out = sortDevices([mk('a', 'known', 10), mk('b', 'new', 5), mk('c', 'suspicious', 1), mk('d', null, 99), mk('e', 'new', 9)]);
  assert.deepEqual(out.map(d => d.mac), ['c', 'e', 'b', 'a', 'd']);
});

// ── Time ─────────────────────────────────────────────────────────────────

test('time helpers: null stays a dash', () => {
  assert.equal(formatTs(null), '–');
  assert.equal(formatTs(Number.NaN), '–');
  assert.equal(formatRelativeTs(null, 0), '–');
  const nowMs = 1_800_000_000_000;
  assert.equal(formatRelativeTs(1_800_000_000 - 120, nowMs), 'vor 2 min');
  assert.equal(formatRelativeTs(1_800_000_000 - 3 * 3600, nowMs), 'vor 3 h');
  assert.equal(formatRelativeTs(1_800_000_000, nowMs), 'jetzt');
  assert.equal(shortId('rtr_0123456789abcdef'), 'rtr_012345…');
  assert.equal(shortId(null), '–');
});

// ── Filters ──────────────────────────────────────────────────────────────

test('timeline filters: default is "no filter"; the request carries only what is set', () => {
  assert.equal(filtersAreDefault(DEFAULT_FILTERS), true);
  assert.equal(filtersAreDefault({ ...DEFAULT_FILTERS, severity: 'warning' }), false);
  assert.deepEqual(toOverviewFilters(DEFAULT_FILTERS, 1000), {});
  assert.deepEqual(toOverviewFilters({ range: '1h', routerId: 'rtr_1', category: 'wifi', severity: 'critical', client: 'cli_x' }, 10_000), {
    since: 6400, routerId: 'rtr_1', category: 'wifi', severity: 'critical', client: 'cli_x',
  });
  assert.equal(toOverviewFilters({ ...DEFAULT_FILTERS, severity: 'nonsense' }, 1).severity, undefined);
});

test('router ids come from incidents, timeline and detection sources, sorted and unique', () => {
  const o = parseOverview({
    incidents: [{ id: 'sec_1', router_id: 'rtr_b' }],
    timeline: [{ router_id: 'rtr_a' }, { router_id: 'rtr_b' }, {}],
  });
  assert.deepEqual(routerIds(o, null), ['rtr_a', 'rtr_b']);
  assert.deepEqual(routerIds(o, { enabled: true, active: true, detections: [], sources: { rtr_c: [] }, logPath: { setting: null, status: [], receiver: null } }), ['rtr_a', 'rtr_b', 'rtr_c']);
});

// ── Settings form ────────────────────────────────────────────────────────

const SETTINGS = { enabled: true, logPath: 'off', syslogPort: 5514, syslogHost: '0.0.0.0', thresholdCount: 0, zoneCount: 0 };

test('settings update sends only the changed fields', () => {
  const draft = draftFromSettings(SETTINGS);
  assert.deepEqual(buildSettingsUpdate(SETTINGS, draft), { update: {}, error: null });
  assert.deepEqual(buildSettingsUpdate(SETTINGS, { ...draft, enabled: false }).update, { enabled: false });
  assert.deepEqual(buildSettingsUpdate(SETTINGS, { ...draft, logPath: 'syslog' }).update, { log_path: 'syslog' });
  assert.deepEqual(buildSettingsUpdate(SETTINGS, { ...draft, logPath: 'syslog', syslogPort: '6514' }).update, { log_path: 'syslog', syslog_port: 6514 });
});

test('the built-in collector can be chosen, an unknown path is refused', () => {
  const pick = logPath => buildSettingsUpdate(SETTINGS, { ...draftFromSettings(SETTINGS), logPath });
  assert.deepEqual(pick('collector'), { update: { log_path: 'collector' }, error: null });
  assert.match(pick('ftp').error, /Unbekannter/);
  const cur = { ...SETTINGS, logPath: 'collector' };
  assert.deepEqual(buildSettingsUpdate(cur, { ...draftFromSettings(cur), enabled: false }).update, { enabled: false });
});

test('the receiver address is checked and sent only while syslog is chosen', () => {
  const syslog = { ...SETTINGS, logPath: 'syslog' };
  const set = (cur, syslogHost) => buildSettingsUpdate(cur, { ...draftFromSettings(cur), syslogHost });
  assert.deepEqual(set(syslog, '192.0.2.5').update, { syslog_host: '192.0.2.5' });
  assert.match(set(syslog, 'ha.example.org').error, /IPv4/);
  assert.deepEqual(set(SETTINGS, 'x'), { update: {}, error: null });
});

test('the syslog port is checked (1024-65535) only while syslog is chosen', () => {
  assert.equal(portError('5514'), null);
  assert.match(portError('80'), /zwischen 1024 und 65535/);
  assert.match(portError('70000'), /zwischen/);
  assert.match(portError('abc'), /Portnummer/);
  assert.match(portError(''), /Portnummer/);
  const syslog = { ...SETTINGS, logPath: 'syslog' };
  assert.match(buildSettingsUpdate(syslog, { ...draftFromSettings(syslog), syslogPort: '22' }).error, /zwischen/);
  // not syslog: a garbage port is ignored, not sent
  assert.deepEqual(buildSettingsUpdate(SETTINGS, { ...draftFromSettings(SETTINGS), syslogPort: 'x' }), { update: {}, error: null });
});

// ── Source guards: untrusted text, privacy, wording ──────────────────────

const SRC = readdirSync(here).filter(f => /\.(ts|tsx)$/.test(f)).map(f => [f, readFileSync(join(here, f), 'utf8')]);

test('no file of the tab renders HTML from the server, logs, or stores anything', () => {
  assert.ok(SRC.length >= 12);
  for (const [name, text] of SRC) {
    assert.doesNotMatch(text, /dangerouslySetInnerHTML/, `${name}: dangerouslySetInnerHTML`);
    assert.doesNotMatch(text, /\binnerHTML\b/, `${name}: innerHTML`);
    assert.doesNotMatch(text, /console\.(log|info|warn|error|debug)/, `${name}: console`);
    assert.doesNotMatch(text, /(localStorage|sessionStorage|indexedDB|document\.cookie)/, `${name}: browser storage`);
  }
});

test('the user-facing texts never say "Angriff" or "Einbruch" as a verdict', () => {
  for (const [name, text] of SRC) {
    const noComments = text.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    assert.doesNotMatch(noComments, /\b(Angriff|Angriffe|Einbruch|Einbrüche|Hacker|gehackt)\b/i, name);
  }
});

// ── Review 3 of PR 58 ────────────────────────────────────────────────────

test('review3_3: the removed DNS-name option is gone from types, form and texts', () => {
  const v = parseSettingsView({ settings: { enabled: true, log_path: 'off', syslog_port: 5514, keep_dns_names: true, thresholds: {}, subnet_zones: {} } });
  assert.equal('keepDnsNames' in v.settings, false);
  const draft = draftFromSettings(v.settings);
  assert.equal('keepDnsNames' in draft, false);
  // even a stale draft field is never sent
  assert.deepEqual(buildSettingsUpdate(v.settings, { ...draft, keepDnsNames: true }), { update: {}, error: null });
  for (const [name, text] of SRC) {
    assert.doesNotMatch(text, /keep_?dns_?names/i, name);
    assert.doesNotMatch(text, /DNS-Namen behalten/, name);
  }
});

test('review3_7: a status change sends nothing until it is confirmed', () => {
  const chosen = statusStep('open', null, { kind: 'choose', status: 'resolved' });
  assert.deepEqual(chosen, { pending: 'resolved', send: null });
  assert.deepEqual(statusStep('open', chosen.pending, { kind: 'cancel' }), { pending: null, send: null });
  assert.deepEqual(statusStep('open', chosen.pending, { kind: 'confirm' }), { pending: 'resolved', send: 'resolved' });
  // the current status, an unknown one, or a confirm without a choice: nothing
  assert.deepEqual(statusStep('resolved', null, { kind: 'choose', status: 'resolved' }), { pending: null, send: null });
  assert.deepEqual(statusStep('open', null, { kind: 'choose', status: 'deleted' }), { pending: null, send: null });
  assert.deepEqual(statusStep('open', null, { kind: 'confirm' }), { pending: null, send: null });
  assert.deepEqual(statusStep('resolved', 'resolved', { kind: 'confirm' }), { pending: null, send: null });
  for (const s of ['open', 'confirmed', 'resolved']) assert.ok(STATUS_CONFIRM[s], s);
  assert.match(STATUS_CONFIRM.resolved, /erledigt/);
  // the incident view goes through the step: no button sends a status directly
  const view = SRC.find(([n]) => n === 'SecurityIncident.tsx')[1];
  assert.match(view, /statusStep\(/);
  assert.doesNotMatch(view, /onClick=\{\(\) => void setStatus\(/);
});

test('review3 panel: "nicht bereit" is shown as such, never as "no findings" and never green', () => {
  const o = parseOverview({
    enabled: true, active: true, ready: false, not_ready_reason: 'module_key_missing',
    score: { score: null, coverage: 80, cap: 100, reason: 'not ready: module_key_missing' }, incidents: [],
  });
  assert.equal(o.ready, false);
  assert.equal(o.notReadyReason, 'module_key_missing');
  const v = scoreView(o.score, o.ready);
  assert.equal(v.known, false);
  assert.equal(v.headline, 'Nicht bereit');
  assert.equal(v.tone, 'muted');
  assert.doesNotMatch(v.note, /keine (aktiven )?Hinweise/i);
  assert.match(notReadyText(o.notReadyReason), /nicht bereit/i);
  assert.match(notReadyText(o.notReadyReason), /Enterprise Core/);
  assert.match(notReadyText('something_new'), /nicht bereit/i);
  assert.match(scoreReasonText(o.score.reason), /Schlüssel/);
  assert.equal(parseOverview({ ready: true }).ready, true);
  assert.equal(parseOverview({}).ready, false); // unknown is not "ready"
  assert.equal(parseOverview({}).notReadyReason, null);
  assert.equal(scoreView({ score: 90, coverage: 100, cap: 100, reason: null, factors: [], routers: 1 }, true).tone, 'ok');
});

test('review4 panel: the store limits parse per class; unknown values stay unknown', () => {
  const o = parseOverview({ limits: {
    incident_cap: 100, incidents_cap_dropped: 0, log_incident_quota: 50, log_incidents: 50,
    incidents_log_quota_dropped: 7, other_incident_quota: 50, other_incidents: 12,
    incidents_other_quota_dropped: 2, incidents_displaced: 9, events_throttled: 'x',
  } });
  assert.deepEqual(o.limits, {
    incidentCap: 100, incidentsCapDropped: 0, logIncidentQuota: 50, logIncidents: 50,
    incidentsLogQuotaDropped: 7, otherIncidentQuota: 50, otherIncidents: 12,
    incidentsOtherQuotaDropped: 2, wifiIncidentQuota: null, otherReservedNonWifi: null,
    wifiIncidents: null, incidentsWifiQuotaDropped: null, eventsThrottled: null,
  });
  const lines = limitLines(o.limits);
  assert.ok(lines.some(l => /Logzeilen/.test(l.name) && l.value === '50 von höchstens 50' && l.tone === 'warn'));
  assert.ok(lines.some(l => /Log-Quote/.test(l.name) && l.value === '7' && l.tone === 'warn'));
  assert.ok(lines.some(l => /^Gespeicherte.*WLAN/.test(l.name) && l.value === '12 von höchstens 50' && l.tone === 'muted'));
  assert.ok(lines.some(l => /^Nicht gespeichert.*WLAN/.test(l.name) && l.value === '2' && l.tone === 'warn'));
  assert.ok(!lines.some(l => /[Vv]erdrängt/.test(l.name))); // displacement is gone (review 4)
  assert.ok(lines.some(l => /Obergrenze/.test(l.name) && l.value === '0' && l.tone === 'muted'));
  assert.ok(!lines.some(l => /[Gg]edrosselt/.test(l.name))); // unknown: not shown as 0
  assert.deepEqual(limitLines(parseOverview({}).limits), []);
});

test('low4 panel: the Wi-Fi share of the other class and its reserve are shown (1.46.2)', () => {
  const o = parseOverview({ limits: {
    other_incident_quota: 50, other_incidents: 42, wifi_incident_quota: 40, other_reserved_non_wifi: 10,
    wifi_incidents: 40, incidents_wifi_quota_dropped: 60,
  } });
  assert.equal(o.limits.wifiIncidentQuota, 40);
  assert.equal(o.limits.otherReservedNonWifi, 10);
  const lines = limitLines(o.limits);
  const share = lines.find(l => /^Davon WLAN/.test(l.name));
  assert.ok(share && share.value === '40 von höchstens 40' && share.tone === 'warn');
  assert.match(share.name, /10 Plätze bleiben für Konfiguration und Geräte/);
  assert.ok(lines.some(l => /WLAN-Quote voll/.test(l.name) && l.value === '60' && l.tone === 'warn'));
  // unknown stays unknown: no share line without the backend values
  assert.ok(!limitLines(parseOverview({ limits: { other_incident_quota: 50, other_incidents: 1 } }).limits)
    .some(l => /WLAN-Quote|Davon WLAN/.test(l.name)));
  assert.equal(TIMELINE_KIND_LABEL.wifi_quota_reached, 'Quote für WLAN-Hinweise erreicht');
});

test('review3 panel: rate_limited is a German limitation; the log path counts limited routers', () => {
  const v = parseDetectionsView({
    detections: [{ id: 'fw_blocked', availability: 'limited', reason: 'rate_limited', limitations: ['rate_limited'] }],
    log_path: { setting: 'syslog', status: [], receiver: null, rate_limited_routers: 2 },
  });
  assert.equal(v.logPath.rateLimitedRouters, 2);
  assert.match(detectionNotes(v.detections[0])[0], /verworfen/);
  assert.match(reasonText(['rate_limited']), /verworfen/);
  assert.equal(parseDetectionsView({ log_path: {} }).logPath.rateLimitedRouters, null);
  assert.equal(parseOverview({ log_path: { rate_limited_routers: 'x' } }).logPath.rateLimitedRouters, null);
  assert.match(rateLimitedText(1), /einem Router/);
  assert.match(rateLimitedText(2), /2 Routern/);
  assert.match(rateLimitedText(2), /5 Minuten/);
  assert.equal(rateLimitedText(0), null);
  assert.equal(rateLimitedText(null), null);
});

test('review3 panel: every timeline kind of the backend has a German label (drift guard)', () => {
  for (const k of ['log_quota_reached', 'other_quota_reached', 'wifi_quota_reached', 'incident_seen_again', 'cap_reached']) {
    assert.ok(TIMELINE_KIND_LABEL[k] && TIMELINE_KIND_LABEL[k] !== k, k);
  }
  const py = join(here, '..', '..', '..', '..', 'security_center.py');
  if (!existsSync(py)) return;
  const src = readFileSync(py, 'utf8');
  const kinds = new Set([
    ...[...src.matchAll(/_note_once\(\s*"([a-z_]+)"/g)].map(m => m[1]),
    ...[...src.matchAll(/self\._timeline\(\s*[^,()]+,\s*"([a-z_]+)"/g)].map(m => m[1]),
  ]);
  assert.ok(kinds.size >= 8, [...kinds].join(','));
  for (const k of kinds) assert.ok(TIMELINE_KIND_LABEL[k], `label for ${k}`);
});

test('review3 panel: 409 not_ready and the guard refusal (403) get their own understandable texts', () => {
  const nr = errorInfo(new SecurityApiError(409, 'not_ready'));
  assert.equal(nr.kind, 'not_ready');
  assert.match(nr.message, /nicht bereit/);
  assert.equal(nr.retry, true);
  assert.equal(errorInfo(new SecurityApiError(409, 'disabled')).kind, 'disabled');
  const guard = errorInfo(new SecurityApiError(403, 'authorization_denied', { reason: 'authorization_failed' }));
  assert.equal(guard.kind, 'forbidden');
  assert.match(guard.message, /abgelehnt/);
  assert.match(errorInfo(new SecurityApiError(403, 'authorization_denied')).message, /Administratoren/);
});

test('review3 panel: from_logs is a strict flag on incidents', () => {
  const o = parseOverview({ incidents: [{ id: 'sec_1', from_logs: true }, { id: 'sec_2', from_logs: 'yes' }, { id: 'sec_3' }] });
  assert.deepEqual(o.incidents.map(i => i.fromLogs), [true, false, false]);
});

test('cov panel: fleet sources say "von N von M Routern"; unknown stays unknown', () => {
  assert.equal(fleetText({ routersDelivering: 1, routers: 2, rateLimited: 0 }), '1 von 2 Routern');
  assert.equal(fleetText({ routersDelivering: 1, routers: 1, rateLimited: 0 }), '1 von 1 Router');
  assert.equal(fleetText({ routersDelivering: 0, routers: 2, rateLimited: 0 }), 'von keinem der 2 Router');
  assert.equal(fleetText({ routersDelivering: 0, routers: 1, rateLimited: null }), 'von keinem Router');
  // a rate-limited supplier stays "eingeschränkt"
  assert.match(fleetText({ routersDelivering: 1, routers: 2, rateLimited: 1 }), /^1 von 2 Routern, eingeschränkt/);
  // unknown counts are never guessed
  assert.equal(fleetText({ routersDelivering: null, routers: 2, rateLimited: 0 }), null);
  assert.equal(fleetText({ routersDelivering: 1, routers: 0, rateLimited: 0 }), null);
  assert.equal(fleetText(null), null);
  assert.equal(fleetText(undefined), null);
  const o = parseOverview({ coverage: { fleet: { a: { routers_delivering: 'x', routers: 'y' }, b: 3 } } });
  assert.deepEqual(o.coverage.fleet, {});
  assert.deepEqual(parseOverview({}).coverage.fleet, {});
});

test('cov panel: the log path view and the coverage list show the same N of M', () => {
  const FW = 'security.center.firewall_log';
  const DNS = 'security.center.dns_query_log';
  const o = parseOverview({
    coverage: {
      value: 85, available: [FW], stale: [], missing: [DNS],
      fleet: {
        [FW]: { routers_delivering: 1, routers: 2, rate_limited: 0 },
        [DNS]: { routers_delivering: 0, routers: 2, rate_limited: 0 },
      },
    },
    log_path: {
      setting: 'syslog', receiver: null, rate_limited_routers: 0,
      status: [
        { source: FW, availability: 'available', reason: 'ok', last_ok: 1, routers_delivering: 1, routers: 2, rate_limited: 0 },
        { source: DNS, availability: 'not_available', reason: 'no_data_yet', last_ok: null, routers_delivering: 0, routers: 2, rate_limited: 0 },
      ],
    },
  });
  for (const s of o.logPath.status) {
    assert.equal(fleetText(s.fleet), coverageFleetText(o.coverage, s.source), s.source);
  }
  assert.equal(coverageFleetText(o.coverage, FW), '1 von 2 Routern');
  assert.equal(coverageFleetText(o.coverage, 'config.drift'), null); // worst-status sources: no N of M
  // per-router statuses carry no fleet counts
  const d = parseDetectionsView({ sources: { r1: { [FW]: { source: FW, availability: 'not_available', reason: 'sender_unknown' } } } });
  assert.equal(d.sources.r1[0].fleet, null);
});

test('a detection that lacks a source on some routers does not claim "no data yet"', () => {
  const d = { id: 'fw_blocked', reason: ['no_data_yet'], missing: ['security.center.firewall_log'], limitations: [], learning: false, formatUnconfirmed: false };
  assert.deepEqual(detectionGapLines({ ...d, availability: 'limited' }), ['Bei einigen Routern fehlt die Quelle: Firewall-Log']);
  assert.deepEqual(detectionGapLines({ ...d, availability: 'not_available' }),
    ['Grund: noch keine Daten empfangen', 'Fehlende Quelle: Firewall-Log']);
  assert.deepEqual(detectionGapLines({ ...d, availability: 'available' }), []);
});

test('evidence of the detectors reads as German text, unknown text stays', async () => {
  const { evidenceText } = await import('./securityLogic.ts');
  assert.equal(evidenceText('login_failures=9'), 'Fehlgeschlagene Anmeldungen: 9');
  assert.equal(evidenceText('connected_after=False'), 'Danach verbunden: nein');
  assert.equal(evidenceText('window_s=600'), 'Zeitraum: 10 min');
  assert.equal(evidenceText('zone=guest'), 'Zone: guest');
  assert.equal(evidenceText('etwas anderes'), 'etwas anderes');
  assert.equal(evidenceText('constructor=1'), 'constructor=1');
});

test('every evidence key of the rules has a German label', async () => {
  const { readFileSync } = await import('node:fs');
  const { evidenceText } = await import('./securityLogic.ts');
  const source = readFileSync(new URL('../../../../../security_rules.py', import.meta.url), 'utf8');
  const keys = [...source.matchAll(/f?"([a-z_]+)=\{?/g)].map(m => m[1]);
  assert.ok(keys.length > 15);
  for (const key of new Set(keys)) assert.notEqual(evidenceText(`${key}=1`), `${key}=1`, key);
});

test('every detector and every evidence key of the backend has German words', async () => {
  const { readFileSync } = await import('node:fs');
  const { evidenceText, detectionTitle, detectorSource } = await import('./securityLogic.ts');
  const { PLAIN } = await import('./securitySimple.ts');
  const source = readFileSync(new URL('../../../../../security_center.py', import.meta.url), 'utf8');
  const titles = source.split('TITLES: Mapping[str, str] = {')[1].split('\n}')[0];
  const ids = [...titles.matchAll(/^ {4}"([a-z_]+)":/gm)].map(m => m[1]);
  assert.ok(ids.length >= 19);
  for (const id of ids) {
    assert.ok(PLAIN[id], `everyday words for ${id}`);
    assert.notEqual(detectionTitle(id), id);
    assert.notEqual(detectorSource(id), null, id);
  }
  for (const [raw, text] of [
    ['via=ssh+web', 'Zugang über: SSH und Weboberfläche'], ['from_internet=False', 'Aus dem Internet: nein'],
    ['risk=high', 'Risiko: hoch'], ['signal=-60', 'Empfang in dBm: -60'], ['origin=upnp', 'Geöffnet durch: ein Gerät selbst (UPnP)'],
  ]) assert.equal(evidenceText(raw), text);
});

test('every sentence the backend stores is known to serverText (the English panel translates it there)', async () => {
  const { readFileSync } = await import('node:fs');
  const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
  const known = read('../../utils/serverText.ts');
  const source = read('../../../../../security_center.py');
  const blocks = [...source.matchAll(/^(?:TEXT_\w+|HINT_\w+)(?:: [^=]+)? = (\(\n[\s\S]*?\n\)|".*")$/gm)].map(m => m[1]);
  for (const name of ['TITLES', 'HINTS', 'NOTICE_TEXTS']) {
    const body = source.split(`${name}: Mapping[str, str] = {`)[1].split('\n}')[0];
    blocks.push(...[...body.matchAll(/: (\(\n[\s\S]*?\n {4}\)|".*"),/g)].map(m => m[1]));
  }
  const events = [...read('../../../../../coordinator.py').matchAll(/"message": (".*"),/g)].map(m => m[1]);
  assert.equal(events.length, 6);
  blocks.push(...events);
  const sentences = blocks.map(b => [...b.matchAll(/"(.*?)"/g)].map(m => m[1]).join('')).flatMap(s => s.split('{areas}'));
  assert.ok(sentences.length >= 40, `${sentences.length} sentences found`);
  for (const s of sentences) assert.ok(known.includes(`'${s}': '${s}'`), s);
});

test('a hint about our own address names the router or Home Assistant, and evidence stands in words', async () => {
  const { clientText, evidenceText, parseIncident, roleNote } = await import('./securityLogic.ts');
  const inc = more => parseIncident({ id: 'sec_1', has_client: true, ...more });
  const ha = inc({ client: '192.0.2.5', client_role: 'home_assistant' });
  assert.equal(clientText(ha), 'Home Assistant (192.0.2.5)');
  assert.match(roleNote(ha), /kein fremdes Gerät/);
  assert.equal(clientText(inc({ client: '127.0.0.1', client_role: 'router' })), 'Der Router selbst (127.0.0.1)');
  const ap = inc({ client: '192.0.2.7', client_name: 'Dachboden', client_role: 'own_router' });
  assert.equal(clientText(ap), 'Dachboden (192.0.2.7)');
  assert.match(roleNote(ap), /eigenen Router/);
  const other = inc({ client: '192.0.2.9', client_name: 'Drucker', client_role: 'x' });
  assert.equal(clientText(other), 'Drucker (192.0.2.9)');
  assert.equal(roleNote(other), null);
  assert.equal(clientText(inc({})), 'Gerät (nicht zuordenbar)');
  for (const [raw, text] of [
    ['state=suspicious', 'Einstufung: mehrere Auffälligkeiten'], ['indicator=assoc_burst', 'Auffälligkeit: Viele Verbindungsversuche'],
    ['indicator=mac_spoof', 'Auffälligkeit: Gleichzeitig an zwei Routern gesehen'], ['radios=2', 'Funkmodule: 2'], ['windows=2', 'Zeiträume in Folge: 2'],
  ]) assert.equal(evidenceText(raw), text);
});

test('the score says what lowers it and what to do, biggest deduction first', async () => {
  const { FACTOR_ADVICE, FACTOR_LABEL, scoreReasons } = await import('./securityLogic.ts');
  const f = (id, deduction) => ({ id, deduction, weight: 30, assessable: deduction !== null, partial: false, limitations: [], missing: [] });
  const score = { score: 80, coverage: 94, cap: 97, reason: null, routers: 1, unrecognizedRecent: 5,
    factors: [f('unknown_devices', 2.5), f('active_incidents', 12.5), f('segmentation', 0), f('login_failures', null), f('detection_coverage', 0.3)] };
  assert.deepEqual(scoreReasons(score).map(r => r.id), ['active_incidents', 'unknown_devices']);
  assert.match(scoreReasons(score)[0].text, /12,5/);
  for (const id of Object.keys(FACTOR_LABEL)) if (id !== 'detection_coverage') assert.ok(FACTOR_ADVICE[id], id);
});
