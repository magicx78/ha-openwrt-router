import test from 'node:test';
import assert from 'node:assert/strict';
import { routerIdOfEntry, routerName, setRouterNames } from './routerNames.ts';
import { routerLabel } from '../enterprise/wifi/wifiLogic.ts';
import { shortId } from '../enterprise/security/securityLogic.ts';

const RID = `rtr_${'a1'.repeat(16)}`;

test('router ids become names once the snapshot named them', () => {
  assert.equal(shortId(RID), 'rtr_a1a1a1…');
  assert.equal(routerLabel(RID), 'Router a1a1a1');
  setRouterNames({ [RID]: 'Flur', bad: 3, empty: ' ' });
  assert.equal(shortId(RID), 'Flur');
  assert.equal(routerLabel(RID), 'Flur');
  assert.equal(routerName('bad'), null);
  assert.equal(routerName('empty'), null);
  assert.equal(routerName('constructor'), null);
});

test('an answer without names keeps the known ones (older backend)', () => {
  setRouterNames({ [RID]: 'Flur' });
  setRouterNames(undefined);
  setRouterNames([]);
  assert.equal(routerName(RID), 'Flur');
  setRouterNames({});
  assert.equal(routerName(RID), null);
});

test('a router of the topology is found by its entry id', () => {
  setRouterNames({ [RID]: 'Flur' }, { entry1: RID, bad: 5 });
  assert.equal(routerIdOfEntry('entry1'), RID);
  for (const x of ['bad', 'toString', '', null, undefined]) assert.equal(routerIdOfEntry(x), null);
  setRouterNames({ [RID]: 'Flur' });
  assert.equal(routerIdOfEntry('entry1'), RID, 'an answer without the map keeps the known one');
});
