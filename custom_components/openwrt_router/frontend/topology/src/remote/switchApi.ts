/**
 * switchApi.ts — press a switch entity of this integration
 * (remote_entities.py). The rules (who may switch, a tunnel in use) are
 * checked by the entity, never here.
 */

import type { HassLike } from '../api';

export type SetSwitch = (entity: string, on: boolean) => Promise<void>;

export function createSetSwitch(getHass: () => HassLike | null): SetSwitch {
  return async (entity, on) => {
    const hass = getHass();
    if (!hass?.callService) throw new Error('no connection');
    await hass.callService('switch', on ? 'turn_on' : 'turn_off', {}, { entity_id: entity }, false);
  };
}

const TEXT: Record<string, string> = {
  remote_not_allowed: 'Das dürfen nur Administratoren.',
  port_forward_gone: 'Diese Portfreigabe gibt es auf dem Router so nicht mehr. Drücke auf „Neu prüfen“.',
  repair_running: 'Auf dem Router läuft gerade eine Reparatur. Versuche es in ein paar Minuten noch einmal.',
};

/** The reason Home Assistant names; '' when it names none. */
export function switchErrorKey(err: unknown): string {
  const key = err && typeof err === 'object' ? (err as { translation_key?: unknown }).translation_key : undefined;
  return typeof key === 'string' ? key : '';
}

export function switchErrorText(err: unknown): string {
  return TEXT[switchErrorKey(err)] ?? 'Das hat nicht geklappt. Der Router hat die Änderung nicht bestätigt.';
}
