// Two quick taps at one place whose content changed in between (useSecondTap.ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { SECOND_TAP_MS, SECOND_TAP_PX, isSecondTap } from './useSecondTap.ts';

const row = { name: 'row' };
const save = { name: 'save' };
const first = { target: row, x: 100, y: 200, at: 1000 };

test('a quick second tap on what has just appeared there is not meant', () => {
  assert.equal(isSecondTap(first, { target: save, x: 103, y: 198, at: 1200 }), true);
});

test('the first tap, a later one, one elsewhere and one on the same element count', () => {
  assert.equal(isSecondTap(null, first), false);
  assert.equal(isSecondTap(first, { ...first, target: save, at: 1000 + SECOND_TAP_MS }), false);
  assert.equal(isSecondTap(first, { ...first, target: save, x: 101 + SECOND_TAP_PX, at: 1100 }), false);
  assert.equal(isSecondTap(first, { ...first, at: 1100 }), false);
});
