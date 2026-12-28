/**
 * cardStore.ts — one snapshot for all cards of a page.
 *
 * Several cards share one request every 30 s (as often as the panel). Nothing
 * is fetched while no card is on screen or the browser tab is hidden.
 */

import { apiRequest, fetchTopologyData, TopologyFetchError, type HassLike } from '../api';
import type { KnownDevice, KnownDevices } from '../records/recordApi';
import type { TopologyData } from '../types';

export const REFRESH_MS = 30_000;

export interface CardState {
  data: TopologyData | null;
  /** When `data` arrived (ms). */
  at: number;
  error: { status: number | null } | null;
}

type Fetch = (hass: HassLike) => Promise<TopologyData>;
type FetchKnown = (hass: HassLike) => Promise<KnownDevices>;
/** The device list changes slowly: names, last addresses. */
const KNOWN_MS = 5 * 60_000;

export class CardStore {
  state: CardState = { data: null, at: 0, error: null };
  private hass: HassLike | null = null;
  private listeners = new Set<() => void>();
  private timer: ReturnType<typeof setInterval> | null = null;
  private busy = false;
  private tried = 0;
  private knownTried = 0;
  /** MAC in lower case -> device; empty until a card asked for it. */
  known: ReadonlyMap<string, KnownDevice> = new Map();

  constructor(
    private readonly fetchData: Fetch = fetchTopologyData,
    private readonly now: () => number = Date.now,
    private readonly fetchKnown: FetchKnown = hass => apiRequest(() => hass, 'GET', 'openwrt_router/devices'),
  ) {}

  /**
   * Names of absent devices, for a list or search that shows them. Without an
   * answer the names of the trackers stay.
   */
  async loadKnown(): Promise<void> {
    if (!this.hass || (this.knownTried && this.now() - this.knownTried < KNOWN_MS)) return;
    this.knownTried = this.now();
    try {
      const { devices } = await this.fetchKnown(this.hass);
      this.known = new Map(devices.map(d => [d.mac.toLowerCase(), d]));
    } catch { return; }
    this.listeners.forEach(l => l());
  }

  setHass(hass: HassLike): void {
    const first = this.hass === null;
    this.hass = hass;
    if (first) void this.refresh();
  }

  subscribe(listener: () => void): () => void {
    this.listeners.add(listener);
    if (this.timer === null) {
      this.timer = setInterval(() => void this.refresh(), REFRESH_MS);
      document.addEventListener('visibilitychange', this.onVisible);
    }
    if (this.now() - this.tried >= REFRESH_MS) void this.refresh();
    return () => {
      this.listeners.delete(listener);
      if (this.listeners.size === 0 && this.timer !== null) {
        clearInterval(this.timer);
        this.timer = null;
        document.removeEventListener('visibilitychange', this.onVisible);
      }
    };
  }

  private onVisible = (): void => {
    if (this.now() - this.tried >= REFRESH_MS) void this.refresh();
  };

  async refresh(): Promise<void> {
    if (!this.hass || this.busy || this.listeners.size === 0 || document.hidden) return;
    this.busy = true;
    this.tried = this.now();
    try {
      const data = await this.fetchData(this.hass);
      this.state = { data, at: this.now(), error: null };
    } catch (err) {
      const status = err instanceof TopologyFetchError ? err.status : null;
      // Old values stay on screen (marked as old), except when access was taken away.
      const keep = status !== 401 && status !== 403 && status !== 410;
      this.state = { data: keep ? this.state.data : null, at: this.state.at, error: { status } };
    } finally {
      this.busy = false;
    }
    this.listeners.forEach(l => l());
  }
}

export function errorText(status: number | null): string {
  if (status === 401 || status === 403) {
    return 'Diese Karte zeigt Netzwerkdaten und ist nur für Administratoren freigegeben. Ein Administrator kann sie in den Optionen der Integration „OpenWrt Router“ freigeben: „Panel für alle Benutzer öffnen“.';
  }
  if (status === 404 || status === 410) return 'Die Integration „OpenWrt Router“ ist gerade nicht geladen.';
  return 'Die Router-Daten konnten nicht geladen werden. Der nächste Versuch läuft automatisch.';
}
