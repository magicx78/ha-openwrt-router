/** helpApi.ts — the check: this browser's own test, then the one route of the backend. */

import { panelRequest, type HassLike } from '../api';
import type { HelpApi } from './helpModel';

// The first one also serves Home Assistant's own icons; example.com is reserved for examples (RFC 2606).
export const PROBE_URLS = ['https://brands.home-assistant.io/_/homeassistant/icon.png', 'https://example.com/'] as const;
const PROBE_MS = 5_000;
const CHECK_MS = 60_000;

type Fetch = (url: string, init: RequestInit) => Promise<unknown>;

async function reaches(url: string, fetchIt: Fetch): Promise<void> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), PROBE_MS);
  try {
    // No cookies, no referrer; the random part keeps every cache out.
    await fetchIt(`${url}?${Math.random().toString(36).slice(2)}`, {
      mode: 'no-cors', cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer', signal: stop.signal,
    });
  } finally {
    clearTimeout(timer);
  }
}

/** True as soon as one address answers; both must stay silent for false. */
export function probeInternet(fetchIt: Fetch = (url, init) => fetch(url, init)): Promise<boolean> {
  return new Promise(resolve => {
    const all = PROBE_URLS.map(url => reaches(url, fetchIt).then(() => resolve(true)));
    void Promise.allSettled(all).then(() => resolve(false));
  });
}

export function createHelpApi(getHass: () => HassLike | null): HelpApi {
  return {
    deviceOnline: () => probeInternet(),
    check: online => {
      let timer: ReturnType<typeof setTimeout>;
      const late = new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error('timeout')), CHECK_MS); });
      return Promise.race([
        panelRequest<never>(getHass, 'POST', 'internet_help', { device_online: online }), late,
      ]).finally(() => clearTimeout(timer));
    },
  };
}
