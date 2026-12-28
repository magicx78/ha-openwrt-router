/** register.ts — the list of changes as the Enterprise tab "Änderungen" (order 47). */

import React from 'react';
import { registerEnterpriseTab } from '../enterprise/registry';
import type { ChangeApi } from './changeApi';
import { ChangesCard } from './ChangesCard';

let api: ChangeApi | null = null;
let admin: () => boolean = () => false;

export function installChanges(client: ChangeApi, isAdmin: () => boolean): void {
  api = client;
  admin = isAdmin;
}

registerEnterpriseTab({
  id: 'changes',
  title: 'Änderungen',
  order: 47,
  component: () => (api ? React.createElement('div', { className: 'changes-tab' }, React.createElement(ChangesCard, { api, expert: true })) : null),
  isAvailable: () => api !== null && admin(),
});
