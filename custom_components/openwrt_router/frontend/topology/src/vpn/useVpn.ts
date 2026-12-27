import { useCallback, useEffect, useRef, useState } from 'react';
import { TopologyFetchError } from '../api';
import type { VpnApi, VpnData } from './vpnApi';

const REFRESH_MS = 60_000;

export function vpnError(err: unknown): string {
  const status = err instanceof TopologyFetchError ? err.status : null;
  if (status === 403) return 'Den VPN-Status dürfen nur Administratoren sehen.';
  if (status === 404) return 'Den VPN-Status gibt es erst nach einem Neustart von Home Assistant.';
  return 'Der VPN-Status lässt sich gerade nicht laden.';
}

/** Loads the VPN status once a minute while the page is visible. */
export function useVpn(api: VpnApi, initial: VpnData | null = null) {
  const [data, setData] = useState<VpnData | null>(initial);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await api.load();
      if (!alive.current) return;
      setData(next);
      setError(null);
    } catch (err) {
      if (alive.current) setError(vpnError(err));
    }
  }, [api]);

  useEffect(() => {
    alive.current = true;
    const visible = () => { if (document.visibilityState === 'visible') void load(); };
    void load();
    const timer = setInterval(visible, REFRESH_MS);
    document.addEventListener('visibilitychange', visible);
    return () => {
      alive.current = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [load]);

  return { data, error, reload: load };
}
