/**
 * haLink.ts — ways from the panel into Home Assistant: the entity dialog of a
 * device, and whether the user may open Home Assistant's settings pages.
 */

interface HaStates {
  states?: Record<string, { attributes?: { mac?: unknown } } | undefined>;
  user?: { is_admin?: boolean };
}

let getHass: () => HaStates | null | undefined = () => null;
let host: EventTarget | null = null;

export function installHaLink(hass: () => HaStates | null | undefined, element: EventTarget): void {
  getHass = hass;
  host = element;
}

/** Home Assistant opens /config pages for administrators only. */
export function mayOpenSettings(): boolean {
  return getHass()?.user?.is_admin === true;
}

/** The device tracker of a MAC address: entity ids are never guessed, people rename them. */
export function trackerOf(mac: string): string | null {
  const wanted = mac.toLowerCase();
  for (const [id, state] of Object.entries(getHass()?.states ?? {})) {
    const own = state?.attributes?.mac;
    if (id.startsWith('device_tracker.') && typeof own === 'string' && own.toLowerCase() === wanted) return id;
  }
  return null;
}

/** Home Assistant's own dialog of an entity; it works for every user. */
export function openMoreInfo(entityId: string): void {
  host?.dispatchEvent(new CustomEvent('hass-more-info', { detail: { entityId }, bubbles: true, composed: true }));
}
