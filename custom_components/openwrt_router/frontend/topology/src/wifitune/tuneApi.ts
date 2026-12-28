/**
 * tuneApi.ts — client of the fleet Wi-Fi tuning. One read route, a POST
 * that starts a neighbour scan and three for the automatic channel choice
 * (switch, channel width, run now); all POSTs are for administrators only.
 */

import { apiRequest, type HassLike } from '../api';
import type { TuneApi } from './tuneModel';

const BASE = 'openwrt_router/enterprise/wifi';

export function createTuneApi(getHass: () => HassLike | null): TuneApi {
  return {
    load: () => apiRequest(getHass, 'GET', `${BASE}/tuning`),
    scan: () => apiRequest(getHass, 'POST', `${BASE}/neighbours/scan`, {}),
    setAuto: enabled => apiRequest(getHass, 'POST', `${BASE}/tuning/automation`, { enabled }),
    setNarrow: enabled => apiRequest(getHass, 'POST', `${BASE}/tuning/automation/width`, { enabled }),
    runAuto: () => apiRequest(getHass, 'POST', `${BASE}/tuning/automation/run`, {}),
  };
}
