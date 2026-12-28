// The ways from the panel into Home Assistant (node:test).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { installHaLink, mayOpenSettings, openMoreInfo, trackerOf } from './haLink.ts';

const states = {
  'sensor.other': { attributes: { mac: 'AC:DE:48:11:22:01' } },
  'device_tracker.renamed_by_hand': { attributes: { mac: 'AC:DE:48:11:22:01' } },
  'device_tracker.phone_app': { attributes: {} },
};

test('nothing is known before the panel is connected', () => {
  assert.equal(trackerOf('ac:de:48:11:22:01'), null);
  assert.equal(mayOpenSettings(), false);
  openMoreInfo('device_tracker.x');
});

test('the tracker is found by its MAC address, whatever its entity id is', () => {
  const host = new EventTarget();
  const seen = [];
  host.addEventListener('hass-more-info', e => seen.push([e.detail.entityId, e.bubbles, e.composed]));
  installHaLink(() => ({ states, user: { is_admin: false } }), host);
  assert.equal(trackerOf('ac:de:48:11:22:01'), 'device_tracker.renamed_by_hand');
  assert.equal(trackerOf('ac:de:48:11:22:02'), null);
  openMoreInfo('device_tracker.renamed_by_hand');
  assert.deepEqual(seen, [['device_tracker.renamed_by_hand', true, true]]);
});

test('only administrators get links to the settings of Home Assistant', () => {
  installHaLink(() => ({ states, user: { is_admin: true } }), new EventTarget());
  assert.equal(mayOpenSettings(), true);
});
