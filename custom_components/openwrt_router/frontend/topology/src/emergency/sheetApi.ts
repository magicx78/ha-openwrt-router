/**
 * sheetApi.ts — types and client of /api/openwrt_router/emergency_sheet
 * (docs/emergency-sheet.md): what only the household knows. Reading is open to
 * everyone who may see the panel, saving is for administrators.
 */

import { apiRequest, TopologyFetchError, type HassLike } from '../api';

export interface SheetNotes {
  /** Config entry id of a router or switch -> where it stands. */
  places: Record<string, string>;
  modem_place: string;
  /** The main router is on the line itself. */
  no_modem: boolean;
  provider: string;
  provider_phone: string;
  helper: string;
  helper_phone: string;
}

export interface SheetData {
  notes: SheetNotes;
  /** Config entry id -> room of the device in Home Assistant. */
  areas: Record<string, string>;
  can_edit: boolean;
}

export interface SheetApi {
  load(): Promise<SheetData>;
  save(notes: SheetNotes): Promise<SheetData>;
}

export function createSheetApi(getHass: () => HassLike | null): SheetApi {
  return {
    load: () => apiRequest(getHass, 'GET', 'openwrt_router/emergency_sheet'),
    save: notes => apiRequest(getHass, 'POST', 'openwrt_router/emergency_sheet', notes),
  };
}

export function sheetErrorText(err: unknown): string {
  const code = err instanceof TopologyFetchError ? err.code : undefined;
  return code === 'authorization_denied'
    ? 'Das dürfen nur Administratoren.'
    : 'Das hat nicht geklappt. Bitte versuche es noch einmal.';
}
