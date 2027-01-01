/**
 * recordApi.ts — types and client of /api/openwrt_router/devices
 * (docs/device-records.md): what the user entered for a device. Reading is
 * open to everyone who may see the panel, changing to administrators; owner
 * and note arrive for administrators only.
 */

import { apiRequest, TopologyFetchError, type HassLike } from '../api';
import { isUnconfirmed } from '../brand/plainError';

export interface DeviceRecord {
  name: string | null;
  kind: string | null;
  /** Missing for readers who are no administrators. */
  owner?: string | null;
  note?: string | null;
}

export interface KnownDevice {
  mac: string;
  ha_name: string | null;
  hostname: string | null;
  ip: string | null;
  manufacturer: string | null;
  vendor: string | null;
  random_mac: boolean;
  /** null: no router saw the device in its last poll. */
  link: 'wifi' | 'cable' | null;
  router: string | null;
  record: DeviceRecord | null;
  /** Trust state of the Security Center; administrators only, null while it is off. */
  trust?: string | null;
}

export interface KnownDevices {
  can_edit: boolean;
  /** All devices; `devices` may be cut. */
  total: number;
  devices: KnownDevice[];
}

export type RecordInput = Record<'name' | 'kind' | 'owner' | 'note', string>;

/** near: is the device in a network of Home Assistant; null: address unknown. */
export interface WakeAnswer { near: boolean | null }

export interface RecordApi {
  isAdmin(): boolean;
  /** `stop` ends the read when nobody waits for it any more (a list that closes). */
  list(stop?: AbortSignal): Promise<KnownDevices>;
  save(mac: string, input: RecordInput): Promise<void>;
  /** "I know this device" for the Security Center. */
  confirm(mac: string): Promise<void>;
  /** Sends the wake signal; nothing tells whether the device woke up. */
  wake(mac: string): Promise<WakeAnswer>;
}

/** `onSaved` reloads the topology, so the new name shows everywhere at once. */
export function createRecordApi(getHass: () => HassLike | null, onSaved: () => void): RecordApi {
  return {
    isAdmin: () => getHass()?.user?.is_admin === true,
    list: stop => apiRequest(getHass, 'GET', 'openwrt_router/devices', undefined, stop),
    save: async (mac, input) => {
      await apiRequest(getHass, 'POST', 'openwrt_router/devices/record', { mac, ...input });
      onSaved();
    },
    confirm: async mac => {
      await apiRequest(getHass, 'POST', 'openwrt_router/security/devices/confirm', { mac });
    },
    wake: mac => apiRequest(getHass, 'POST', 'openwrt_router/devices/wake', { mac }),
  };
}

export const SAVE_UNCLEAR_TEXT = 'Home Assistant hat das Speichern noch nicht bestätigt. Sieh in einer Minute nach, ob die Angaben schon da sind, bevor du noch einmal speicherst.';
export const KNOWN_UNCLEAR_TEXT = 'Name und Notiz sind gespeichert. Ob „Ich kenne dieses Gerät“ gespeichert ist, hat Home Assistant noch nicht bestätigt. Sieh in einer Minute nach.';
/** Nothing tells whether the signal left Home Assistant: first look at the device, then decide. */
export const WAKE_UNCLEAR_TEXT = 'Home Assistant hat noch keine Bestätigung geliefert. Prüfe zuerst, ob das Gerät schon aufgewacht ist.';

export function saveErrorText(err: unknown): string {
  const status = err instanceof TopologyFetchError ? err.status : null;
  if (status === 403) return 'Ändern dürfen das nur Administratoren.';
  if (status === 400) return 'Das lässt sich so nicht speichern. Kürze den Text oder entferne Sonderzeichen.';
  // no answer came back: it may be saved all the same
  if (isUnconfirmed(err)) return SAVE_UNCLEAR_TEXT;
  return 'Nicht gespeichert. Versuche es in einer Minute noch einmal.';
}

export function wakeErrorText(err: unknown): string {
  const status = err instanceof TopologyFetchError ? err.status : null;
  if (status === 403) return 'Aufwecken dürfen nur Administratoren.';
  if (status === 404) return 'Das Gerät ist nicht mehr bekannt. Lade die Seite neu.';
  return 'Das Wecksignal ließ sich nicht senden. Versuche es in einer Minute noch einmal.';
}
