/** whatifApi.ts — one read route, nothing to change. */

import { apiRequest, type HassLike } from '../api';
import type { WhatIfApi } from './whatifModel';

export function createWhatIfApi(getHass: () => HassLike | null): WhatIfApi {
  return { load: () => apiRequest(getHass, 'GET', 'openwrt_topology/what_if') };
}
