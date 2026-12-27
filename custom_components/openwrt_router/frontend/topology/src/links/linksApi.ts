/** linksApi.ts — client of the router tests: one read route, one switch. */

import { apiRequest, type HassLike } from '../api';
import type { LinksApi } from './linksModel';

const BASE = 'openwrt_topology/diagnostics';

export function createLinksApi(getHass: () => HassLike | null): LinksApi {
  return {
    load: () => apiRequest(getHass, 'GET', `${BASE}/links`),
    // On: the diagnosis itself must run too. Off: only the tests stop.
    switchTests: on => apiRequest(getHass, 'POST', `${BASE}/settings`,
      on ? { enabled: true, router_tests: true } : { router_tests: false }),
  };
}
