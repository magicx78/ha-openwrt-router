/**
 * switchApi.ts — press a switch entity of this integration
 * (remote_entities.py). The rules (who may switch, a tunnel in use) are
 * checked by the entity, never here.
 */

import type { HassLike } from '../api';
import { NOT_STORED_TEXT } from '../brand/plainError';

/** `hours`: switch on now and let Home Assistant switch off again after that time (remote_timer.py). */
export type SetSwitch = (entity: string, on: boolean, hours?: number) => Promise<void>;

export function createSetSwitch(getHass: () => HassLike | null): SetSwitch {
  return async (entity, on, hours) => {
    const hass = getHass();
    if (!hass?.callService) throw new Error('no connection');
    if (on && hours) {
      await hass.callService('openwrt_router', 'open_for', { duration: { hours } }, { entity_id: entity }, false);
      return;
    }
    await hass.callService('switch', on ? 'turn_on' : 'turn_off', {}, { entity_id: entity }, false);
  };
}

const TEXT: Record<string, string> = {
  remote_not_allowed: 'Das dürfen nur Administratoren.',
  port_forward_gone: 'Diese Portfreigabe gibt es auf dem Router so nicht mehr. Drücke auf „Neu prüfen“.',
  vpn_access_gone: 'Diesen Zugang gibt es auf dem Router nicht mehr.',
  vpn_access_same_address: 'Nicht eingeschaltet: Ein anderer Zugang, der gerade zugelassen ist, hat dieselbe Adresse und würde sie verlieren. Gib diesem auf dem Router eine eigene Adresse oder schalte zuerst den anderen aus.',
  repair_running: 'Auf dem Router läuft gerade eine Reparatur. Versuche es in ein paar Minuten noch einmal.',
  not_stored: NOT_STORED_TEXT,
  end_not_proven: 'Die längere Zeit gilt, aber Home Assistant konnte nicht bestätigen, dass sie gespeichert ist. Startet Home Assistant jetzt neu, endet der Zugang vielleicht schon zur früheren Zeit. In einer Minute wird noch einmal gespeichert.',
};

/** The reason Home Assistant names; '' when it names none. */
export function switchErrorKey(err: unknown): string {
  const key = err && typeof err === 'object' ? (err as { translation_key?: unknown }).translation_key : undefined;
  return typeof key === 'string' ? key : '';
}

/** "14:30" today, else with the day. */
export function untilText(iso: string, now = new Date()): string {
  const at = new Date(iso);
  const time = at.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  return at.toDateString() === now.toDateString() ? time : `${at.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })} ${time}`;
}

export function switchErrorText(err: unknown): string {
  return TEXT[switchErrorKey(err)] ?? 'Das hat nicht geklappt. Der Router hat die Änderung nicht bestätigt.';
}
