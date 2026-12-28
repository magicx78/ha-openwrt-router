/** placementMock.ts — DEV ONLY: an invented home for `npm run dev` (?placementmock[=empty|good|known|nowifi]). */

import type { Overview, PlacementApi, Room, WalkDevice } from './placementApi';

const room = (id: string, name: string, signal: number, extra: Partial<Room> = {}): Room => ({
  id, name, signal, quality: signal >= -65 ? 'good' : signal >= -75 ? 'fair' : 'poor',
  router: 'Beispiel-Gateway', band: '5g', at: 1_800_000_000, confirmed: true, better: null, near: null, ...extra,
});

const walker = (n: number, name: string | null, group: WalkDevice['group'], router = 'Beispiel-Gateway', extra: Partial<WalkDevice> = {}): WalkDevice => ({
  mac: `02:00:00:00:00:${n.toString(16).padStart(2, '0')}`, name, vendor: null, private: true, router, quality: 'good', group, ...extra,
});
/** As in a real home: two phones of the same name, one without any, many other things. */
const DEVICES: WalkDevice[] = [
  walker(11, 'iPhone', 'likely'),
  walker(12, 'iPhone', 'likely', 'Beispiel-AP', { quality: 'fair' }),
  walker(13, 'iPad', 'carried', 'Beispiel-AP'),
  walker(14, null, 'carried', 'Beispiel-AP', { quality: 'poor' }),
  ...['Fernseher', 'Küche', 'Lampe Flur', 'Saugroboter', 'Steckdose Garage'].map((name, i) => walker(20 + i, name, 'other', undefined, { private: false })),
  walker(30, null, 'other', undefined, { mac: '00:00:5e:00:53:03', private: false, vendor: 'Beispiel GmbH' }),
];

export function createMockPlacementApi(scenario: string): PlacementApi {
  let rooms: Room[] = scenario === 'empty' || scenario === 'nowifi' ? [] : scenario === 'good'
    ? [room('w', 'Wohnzimmer', -52), room('k', 'Küche', -68)]
    : [room('w', 'Wohnzimmer', -52), room('f', 'Flur', -66), room('b', 'Bad', -80, { near: 'f' }), room('g', 'Gästezimmer', -79, { confirmed: false, better: 'Beispiel-AP' })];
  let count = 0;
  const overview = (): Overview => {
    const flur = rooms.find(r => r.id === 'f');
    const weak = rooms.filter(r => r.quality === 'poor');
    const inNear = weak.filter(r => r.confirmed && r.near && flur);
    const between = weak.filter(r => r.confirmed && !r.lost && !(r.near && flur));
    const again = weak.filter(r => !r.confirmed);
    return {
      device: scenario === 'known' ? DEVICES[0].mac : null,
      devices: DEVICES,
      areas: ['Bad', 'Büro', 'Keller', 'Küche'],
      routers: 2,
      rooms,
      advice: [
        ...(inNear.length ? [{ kind: 'place_in' as const, rooms: inNear.map(r => r.id), place: 'f', router: 'Beispiel-Gateway' }] : []),
        ...(between.length ? [{ kind: 'place_between' as const, rooms: between.map(r => r.id), place: null, router: 'Beispiel-Gateway' }] : []),
        ...weak.filter(r => r.lost).map(r => ({ kind: 'place_near' as const, rooms: [r.id], place: null, router: null })),
        ...(again.length ? [{ kind: 'recheck' as const, rooms: again.map(r => r.id), place: null, router: null }] : []),
      ],
    };
  };
  return {
    load: async () => overview(),
    find: async () => ({ devices: [{ ...DEVICES[3], joined_s: 9 }], unreadable: 0 }),
    sample: async (_mac, restart) => {
      if (scenario === 'nowifi') return { status: 'not_found', samples: 0, needed: 6 };
      count = restart ? 1 : count + 1;
      const signal = -76 - (count % 3);
      return { status: 'ok', signal, quality: 'poor', router: 'Beispiel-Gateway', band: '5g', samples: count, needed: 6 };
    },
    keep: async (_mac, name) => {
      count = 0;
      const old = rooms.find(r => r.name.toLowerCase() === name.toLowerCase());
      const next = room(old?.id ?? name, name, -77, { near: old?.near ?? null });
      rooms = old ? rooms.map(r => (r === old ? next : r)) : [...rooms, next];
      return overview();
    },
    unsteady: async (_mac, name) => {
      rooms = [...rooms.filter(r => r.name !== name), room(name, name, -100, { lost: true, router: '' })];
      return overview();
    },
    near: async (id, near) => { rooms = rooms.map(r => (r.id === id ? { ...r, near } : r)); return overview(); },
    remove: async id => { rooms = id === null ? [] : rooms.filter(r => r.id !== id); return overview(); },
  };
}
