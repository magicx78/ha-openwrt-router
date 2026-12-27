// Describe, delete, compare routers, encrypt (R21–R25): logic, client and
// the mock backend end to end (node:test). Invented values only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { configPaths, createConfigApi } from './configApi.ts';
import { ConfigApiError, approveBody, errorInfo, parseVersion } from './configLogic.ts';
import {
  backupHeadline, comparableRouters, comparisonHeadline, convertAgain, deleteWarnings, encryptionMode, encryptionSummary,
  isArchiveLocked, parseComparison, parseDeletePlan, parseEncryption, passphraseProblem, sideTexts,
} from './configArchive.ts';
import { MOCK_CODE, MOCK_PASSPHRASE, createMockConfigApi } from './configMock.ts';

const mock = scenario => createMockConfigApi(scenario, { delayMs: 0, saveBlob: () => {} });
const rejects = (promise, code) => assert.rejects(promise, e => e instanceof ConfigApiError && e.code === code);

test('paths of the new routes', () => {
  assert.equal(configPaths.note('bkp_/1'), 'versions/bkp_%2F1/note');
  assert.equal(configPaths.remove('bkp_1'), 'versions/bkp_1/delete');
  assert.equal(configPaths.compare('rtr_1', 'rtr_&2'), 'compare?left=rtr_1&right=rtr_%262');
  assert.equal(configPaths.encryptionStep('unlock'), 'encryption/unlock');
});

test('a passphrase goes into the body only, never into the address', async () => {
  const calls = [];
  const api = createConfigApi(() => ({ callApi: async () => null, auth: { data: { access_token: 't' } } }), {
    fetch: async (url, init) => { calls.push([url, init.body]); return new Response('{"recovery_code":"AAAAA"}', { status: 200 }); },
  });
  await api.encryptionPrepare('geheime lange passphrase');
  await api.encryptionConfirm('geheime lange passphrase', 'AAAAA');
  await api.encryptionUnlock('geheime lange passphrase');
  for (const [url, body] of calls) {
    assert.doesNotMatch(url, /geheime|AAAAA/);
    assert.match(body, /geheime lange passphrase/);
  }
});

test('setup without a recovery code in the answer is a failure', async () => {
  const api = createConfigApi(() => ({ callApi: async () => null, auth: { data: { access_token: 't' } } }), {
    fetch: async () => new Response('{"active":false}', { status: 200 }),
  });
  await rejects(api.encryptionPrepare('geheime lange passphrase'), 'internal');
});

test('acknowledgements: each belongs to its own approval', () => {
  assert.deepEqual(approveBody({ acknowledgeDelete: true }), { acknowledge_delete: true });
  assert.deepEqual(approveBody({ acknowledgePlaintext: true }), { acknowledge_plaintext: true });
  assert.deepEqual(approveBody({ acknowledgeDelete: false }), {});
});

test('delete warnings: last version, last archive, baseline; a missing answer warns', () => {
  const plan = over => parseDeletePlan({ approval_id: 'apr_1', last_version: false, last_archive: false, baseline: false, ...over });
  assert.deepEqual(deleteWarnings(plan({})), []);
  assert.match(deleteWarnings(plan({ last_version: true, last_archive: true }))[0].text, /letzte brauchbare Sicherung/);
  assert.equal(deleteWarnings(plan({ last_version: true, last_archive: true, baseline: true })).length, 1);
  assert.match(deleteWarnings(plan({ last_archive: true }))[0].text, /letzte Sicherung mit Archiv/);
  assert.match(deleteWarnings(plan({ baseline: true }))[0].text, /verglichen/);
  assert.match(deleteWarnings(parseDeletePlan({ approval_id: 'apr_1' }))[0].text, /letzte brauchbare/);
});

test('delete runs only after request, tick and execution; protected versions refuse', async () => {
  const api = mock('default');
  const { routers } = await api.overview();
  const versions = await api.versions(routers[0].routerId);
  await rejects(api.requestDelete(versions.find(v => v.protected).backupId), 'version_protected');
  const victim = versions[3];
  const plan = await api.requestDelete(victim.backupId);
  await rejects(api.execute(plan.approval.approvalId), 'approval_required');
  await rejects(api.approve(plan.approval.approvalId), 'delete_not_acknowledged');
  await api.approve(plan.approval.approvalId, { acknowledgeDelete: true });
  assert.equal((await api.execute(plan.approval.approvalId)).done, true);
  const left = await api.versions(routers[0].routerId);
  assert.equal(left.length, versions.length - 1);
  assert.ok(!left.some(v => v.backupId === victim.backupId));
});

test('a description is set, cleaned and removed again', async () => {
  const api = mock('default');
  const [router] = (await api.overview()).routers;
  const [v] = await api.versions(router.routerId);
  assert.equal((await api.setNote(v.backupId, '  vor dem\n Umbau ')).note, 'vor dem Umbau');
  assert.equal((await api.setNote(v.backupId, '')).note, null);
});

test('comparison: both sides, usual apart from notable, secrets without a value', async () => {
  const api = mock('default');
  const usable = comparableRouters((await api.overview()).routers);
  assert.ok(usable.every(r => r.enabled && r.versions > 0));
  const c = await api.compare(usable[0].routerId, usable[1].routerId);
  assert.equal(c.changes.filter(x => x.usual).length, c.usual);
  assert.equal(c.notable + c.usual, c.changes.length);
  for (const x of c.changes.filter(y => y.secret)) assert.deepEqual(sideTexts(x), { left: 'geheim', right: 'geheim, aber anders' });
  assert.match(comparisonHeadline(c), /auffällige Unterschiede/);
  await rejects(api.compare(usable[0].routerId, usable[0].routerId), 'invalid_request');
  const same = parseComparison({ left: {}, right: {}, changes: [] });
  assert.equal(comparisonHeadline(same), 'Beide Router sind gleich eingestellt.');
});

test('comparison texts for something only one router has', () => {
  const [a, r, s, whole] = parseComparison({ changes: [
    { op: 'added', config: 'x', section: 'y', old: null, new: '1' },
    { op: 'removed', config: 'x', section: 'y', old: '1', new: null },
    { op: 'added', config: 'x', section: 'y', old: null, new: '***', secret: true },
    { op: 'added', config: 'firewall', section: 'y', old: null, new: { name: 'Regel', proto: ['tcp', 'udp'] } },
  ] }).changes;
  assert.deepEqual(sideTexts(a), { left: 'nicht vorhanden', right: '1' });
  assert.equal(sideTexts(whole).right, 'name: Regel, proto: tcp udp');
  assert.deepEqual(sideTexts(r), { left: '1', right: 'nicht vorhanden' });
  assert.deepEqual(sideTexts(s), { left: 'nicht vorhanden', right: 'vorhanden (geheim)' });
});

test('passphrase rules match the backend', () => {
  assert.match(passphraseProblem('kurz'), /Noch 8 Zeichen/);
  assert.match(passphraseProblem('aaaabbbbaaaa'), /verschiedene/);
  assert.match(passphraseProblem('ab cde '.repeat(40)), /Höchstens/);
  assert.equal(passphraseProblem(MOCK_PASSPHRASE), null);
});

test('encryption state and summary', () => {
  const s = o => parseEncryption(o);
  assert.equal(encryptionMode(s({})), 'off');
  assert.equal(encryptionMode(s({ archives_encrypted: 2 })), 'off_sealed');
  assert.equal(encryptionMode(s({ active: true })), 'locked');
  assert.equal(encryptionMode(s({ active: true, unlocked: true })), 'open');
  assert.equal(encryptionMode(s({ active: true, damaged: true })), 'damaged');
  assert.match(encryptionSummary(s({ archives_encrypted: 1, archives_plain: 3 })), /1 Archiv verschlüsselt, 3 Archive im Klartext/);
  assert.equal(encryptionSummary(s({ archives_encrypted: 1 })), '1 Archiv, verschlüsselt.');
  assert.equal(encryptionSummary(s({})), 'Noch kein Archiv gespeichert.');
});

test('setup, convert in batches, lock, unlock with the recovery code', async () => {
  const api = mock('default');
  const before = await api.encryption();
  assert.equal(before.archivesEncrypted, 0);
  const { recoveryCode } = await api.encryptionPrepare('meine lange passphrase');
  await rejects(api.encryptionConfirm('meine andere passphrase', recoveryCode), 'encryption_state');
  assert.equal((await api.encryption()).active, false);
  const on = await api.encryptionConfirm('meine lange passphrase', recoveryCode);
  assert.equal(on.active, true);
  assert.equal(on.archivesPlain, before.archivesPlain); // nothing changes by itself
  let r;
  let rounds = 0;
  do { r = await api.encryptionConvert(); rounds += 1; } while (convertAgain(r));
  assert.ok(rounds > 1);
  assert.equal(r.status.archivesPlain, 0);
  await api.encryptionLock();
  const [router] = (await api.overview()).routers;
  const v = (await api.versions(router.routerId)).find(x => x.encrypted);
  await assert.rejects(api.validate(v.backupId), isArchiveLocked);
  await rejects(api.encryptionUnlock('falsch'), 'passphrase_wrong');
  assert.equal((await api.encryptionUnlock(MOCK_CODE)).unlocked, true);
  assert.equal((await api.validate(v.backupId)).backupId, v.backupId);
});

test('a new passphrase needs the old one open and replaces it', async () => {
  const api = mock('default');
  const { recoveryCode } = await api.encryptionPrepare('meine lange passphrase');
  await api.encryptionConfirm('meine lange passphrase', recoveryCode);
  await api.encryptionLock();
  await assert.rejects(api.encryptionPrepare('eine neue passphrase'), isArchiveLocked);
  await api.encryptionUnlock('meine lange passphrase');
  const next = await api.encryptionPrepare('eine neue passphrase');
  assert.equal((await api.encryptionConfirm('eine neue passphrase', next.recoveryCode)).active, true);
  await api.encryptionLock();
  await rejects(api.encryptionUnlock('meine lange passphrase'), 'passphrase_wrong');
  assert.equal((await api.encryptionUnlock('eine neue passphrase')).unlocked, true);
});

test('the convert loop ends when nothing moves', () => {
  const r = (converted, remaining) => ({ status: parseEncryption({}), converted, failed: 0, remaining });
  assert.equal(convertAgain(r(5, 3)), true);
  assert.equal(convertAgain(r(0, 3)), false);
  assert.equal(convertAgain(r(5, 0)), false);
});

test('errors get their own German text', () => {
  const info = (status, code, details = {}, wait = null) => errorInfo(new ConfigApiError(status, code, false, details, wait)).message;
  assert.match(info(409, 'archive_locked'), /Passphrase entsperren/);
  assert.match(info(422, 'passphrase_wrong'), /stimmt nicht/);
  assert.match(info(422, 'encryption_state', { reason: 'recovery_code_mismatch' }), /Notfall-Code/);
  assert.match(info(429, 'rate_limited', { reason: 'wait' }, 30), /Zu viele falsche Versuche. Bitte 30 Sekunden/);
  assert.match(info(429, 'rate_limited', { reason: 'min_gap_backup' }, 30), /letzten manuellen Lauf/);
  assert.match(info(404, 'backup_not_found', { reason: 'no_usable_version' }), /noch keine brauchbare Sicherung/);
});

test('versions say whether the archive is encrypted', () => {
  const art = encrypted => ({ backup_id: 'bkp_1', artifacts: [{ kind: 'archive', size_bytes: 1, sha256: 'a', encrypted }] });
  assert.equal(parseVersion(art(true)).encrypted, true);
  assert.equal(parseVersion(art(false)).encrypted, false);
});

test('headline of the card in "Einfach"', () => {
  const r = (name, over = {}) => ({ name, enabled: true, versions: 3, status: 'ok', ...over });
  const head = (...routers) => backupHeadline({ provider: null, pendingApprovals: 0, routers });
  assert.deepEqual([head(r('A'), r('B')).tone, head(r('A'), r('B')).title], ['ok', 'Alle 2 Router sind gesichert']);
  assert.equal(head(r('A'), r('B', { versions: 0 })).tone, 'bad');
  assert.match(head(r('A'), r('B', { versions: 0 })).text, /B/);
  assert.equal(head(r('A'), r('B', { status: 'failed' })).tone, 'warn');
  assert.equal(head(r('A', { enabled: false })).tone, 'unknown');
});

test('a locked download keeps its approval: unlock, then download', async () => {
  const api = mock('encrypted');
  const [router] = (await api.overview()).routers;
  const v = (await api.versions(router.routerId)).find(x => x.encrypted);
  const a = await api.requestExport(v.backupId, 'archive');
  await api.approve(a.approvalId, { acknowledgePlaintext: true });
  await rejects(api.download(a.approvalId), 'archive_locked');
  await api.encryptionUnlock(MOCK_PASSPHRASE);
  assert.match((await api.download(a.approvalId)).filename, /tar\.gz$/);
});
