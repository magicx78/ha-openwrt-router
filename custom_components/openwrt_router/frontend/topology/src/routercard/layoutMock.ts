import type { LayoutApi } from './layoutApi';
import type { Offsets } from './nodeOffsets';

/** Dev page only: keeps the arrangement until the page is reloaded. */
export function mockLayoutApi(admin: boolean): LayoutApi {
  let saved: Offsets = {};
  return {
    isAdmin: () => admin,
    load: async () => saved,
    save: async offsets => (saved = offsets),
  };
}
