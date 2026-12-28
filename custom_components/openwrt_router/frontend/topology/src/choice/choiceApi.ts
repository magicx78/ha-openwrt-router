/** choiceApi.ts — one read route, nothing to change. */

import { apiRequest, type HassLike } from '../api';
import type { ChoiceApi } from './choiceModel';

export function createChoiceApi(getHass: () => HassLike | null): ChoiceApi {
  return { load: () => apiRequest(getHass, 'GET', 'openwrt_router/enterprise/wifi/router_choice') };
}
