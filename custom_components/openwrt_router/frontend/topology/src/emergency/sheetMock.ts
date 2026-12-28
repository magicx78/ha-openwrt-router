/** sheetMock.ts — DEV ONLY: invented entries (?sheetmock=filled|empty|nomodem). */

import type { SheetApi, SheetData } from './sheetApi';

export function mockSheet(scenario = 'filled', admin = true): SheetData {
  const filled = scenario !== 'empty';
  return {
    notes: {
      places: filled ? { gw: 'Flur, im Sicherungsschrank', ap1: 'Büro, auf dem Regal', ap3: 'Wohnzimmer, hinter dem Fernseher', ap4: 'Keller, neben der Heizung', ap5: 'Garage, über der Tür', ap7: 'Laden, unter der Theke', ap8: 'Eingang, oben links', mock_switch: 'Keller, im Netzwerkschrank' } : {},
      modem_place: scenario === 'filled' ? 'Flur, kleiner weißer Kasten' : '',
      no_modem: scenario === 'nomodem',
      provider: filled ? 'Beispiel-Netz' : '',
      provider_phone: filled ? '0800 0000000' : '',
      helper: filled ? 'Alex Beispiel' : '',
      helper_phone: filled ? '0170 0000000' : '',
    },
    areas: filled ? { ap2: 'Dachboden', ap6: 'Arbeitszimmer' } : { gw: 'Flur' },
    can_edit: admin,
  };
}

export function createMockSheetApi(scenario: string, admin: boolean): SheetApi {
  let data = mockSheet(scenario, admin);
  return {
    load: async () => data,
    save: async notes => {
      data = { ...data, notes };
      return data;
    },
  };
}
