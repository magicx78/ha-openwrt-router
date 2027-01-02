// Where the Tab key goes at the ends of a dialog (modalFocus.ts). The dialog
// itself is checked in a real browser: tests/browser/bedienung.test.mjs, C21.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { wrapTo } from './modalFocus.ts';

test('inside the dialog the browser moves the focus', () => {
  assert.equal(wrapTo(false, true, true), null);
  assert.equal(wrapTo(true, true, true), null);
  assert.equal(wrapTo(false, false, true), null);
  assert.equal(wrapTo(true, true, false), null);
});

test('a step over an end goes on at the other one', () => {
  assert.equal(wrapTo(false, true, false), 'first');
  assert.equal(wrapTo(true, false, true), 'last');
});

test('with one stop, or from nowhere, the focus stays in the dialog', () => {
  assert.equal(wrapTo(false, false, false), 'first');
  assert.equal(wrapTo(true, false, false), 'last');
});
