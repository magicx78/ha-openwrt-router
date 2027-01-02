// The wait after a 429 on "Jetzt sichern" (backupLock.ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { backupLockedUntil, lockBackup } from './backupLock.ts';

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
