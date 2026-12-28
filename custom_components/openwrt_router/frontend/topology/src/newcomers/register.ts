/** register.ts — new devices as the Enterprise tab "Neue Geräte", the same card as in "Einfach". */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { GuestApi } from '../simple/guestApi';
import type { NewApi } from './newApi';
import { NewDevicesCard } from './NewDevicesCard';

let api: NewApi | null = null;
let guests: GuestApi | undefined;

/** null: the reader is no administrator, there is no tab. */
export function installNewDevices(client: NewApi | null, guest?: GuestApi): void {
  api = client;
  guests = guest;
}

registerEnterpriseTab({
  id: 'newdevices',
  title: 'Neue Geräte',
  order: 17,
  component: () => (api ? React.createElement('div', { className: 'new-tab' }, React.createElement(NewDevicesCard, { api, guest: guests })) : null),
  isAvailable: () => api !== null,
});
