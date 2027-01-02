// The wait after a 429 on "Jetzt sichern" (backupLock.ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { backupLockedUntil, backupLockVersion, lockBackup, nextBackupUnlock, onBackupLock } from './backupLock.ts';

test('a router stays locked for the whole wait and is free exactly at its end', () => {
  const api = {};
  assert.equal(backupLockedUntil(api, 'r1', 1_000), null);
  assert.equal(lockBackup(api, 'r1', 30, 1_000), 31_000);
  assert.equal(backupLockedUntil(api, 'r1', 1_000), 31_000);
  assert.equal(backupLockedUntil(api, 'r1', 30_999), 31_000);
  assert.equal(backupLockedUntil(api, 'r1', 31_000), null);
});

test('the lock is of one router and one client', () => {
  const api = {};
  lockBackup(api, 'r1', 30, 0);
  assert.equal(backupLockedUntil(api, 'r2', 0), null);
  assert.equal(backupLockedUntil({}, 'r1', 0), null);
});

test('a later answer counts', () => {
  const api = {};
  lockBackup(api, 'r1', 30, 0);
  lockBackup(api, 'r1', 30, 31_000);
  assert.equal(backupLockedUntil(api, 'r1', 40_000), 61_000);
});

test('every view of the client hears of a wait, and the next end is the earliest', () => {
  const api = {};
  let heard = 0;
  const stop = onBackupLock(api, () => { heard += 1; });
  assert.equal(nextBackupUnlock(api, 0), null);
  lockBackup(api, 'r1', 30, 0);
  lockBackup(api, 'r2', 10, 0);
  assert.deepEqual([heard, backupLockVersion(api)], [2, 2]);
  assert.equal(nextBackupUnlock(api, 0), 10_000);
  assert.equal(nextBackupUnlock(api, 10_000), 30_000);
  assert.equal(nextBackupUnlock(api, 30_000), null);
  stop();
  lockBackup(api, 'r1', 30, 40_000);
  assert.equal(heard, 2);
});
