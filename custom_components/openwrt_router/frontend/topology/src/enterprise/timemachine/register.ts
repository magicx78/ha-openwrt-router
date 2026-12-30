/**
 * register.ts — hangs the tab "Protokoll" under "Enterprise", after Traffic
 * Analytics (50); this tab is order 60. It holds the messages (log/, only for
 * administrators) and the Network Time Machine ("Zeitreise"). It adds no
 * bottom-bar entry.
 *
 * Tab components get no props and no hass, so the panel binds its hass getter
 * once (main.tsx, constructor) via bindTimeMachineHass; the tab reads it from
 * here. The tab is offered to every logged-in user: the backend decides what
 * a reader may see (administrators everything; everyone else while the
 * panel is open to all users, without audit, configuration, the Time
 * Machine's references and the client histories; else 403). The switch to
 * the client sessions is shown to administrators only (hass.user.is_admin);
 * the sessions route itself answers 403 to everyone else.
 *
 * 1.52.0: entries with a target (docs/time-machine.md §23) open another
 * Enterprise tab through the registry (openEnterpriseTab); a button is only
 * shown for a tab this user has (isEnterpriseTabAvailable).
 */

import React from 'react';
import { clearEnterpriseEntry, entrySection, isEnterpriseTabAvailable, openEnterpriseTab, peekEnterpriseEntry, registerEnterpriseTab } from '../registry';
import { createTmApi } from './tmApi.ts';
import { LogTab } from '../../log/LogTab';
import type { LogApi } from '../../log/logApi';
import { TAB_ID, TAB_ORDER } from './tmLogic.ts';
import type { JumpTarget, TmApi, TmHass } from './tmTypes';
import type { JumpApi } from './tmUi';
import { TimeMachineView } from './TimeMachineView';

let getHass: () => TmHass | null = () => null;
let client: TmApi | null = null;
let log: LogApi | null = null;

/** Called once by the panel with a getter of its current hass object. */
export function bindTimeMachineHass(getter: () => TmHass | null): void {
  getHass = getter;
  client = createTmApi(getter);
}

/** Called by the panel: the messages of the log. */
export function installLog(api: LogApi | null): void {
  log = api;
}

/** Jumps into the other Enterprise tabs (the registry decides what this user has). */
export const REGISTRY_JUMP: JumpApi = {
  canOpen: tab => isEnterpriseTabAvailable(tab),
  open: (t: JumpTarget) => {
    openEnterpriseTab({ tab: t.tab, objectType: t.objectType, objectId: t.objectId, versionId: t.versionId, routerId: t.routerId });
  },
};

function TimeMachineTab() {
  // the topology opens this tab with a router (context menu "Zeitreise")
  const [router] = React.useState(() => peekEnterpriseEntry(TAB_ID)?.routerId ?? null);
  const [start] = React.useState(() => entrySection(TAB_ID, 'past' as const, 'messages' as const));
  React.useEffect(() => clearEnterpriseEntry(TAB_ID), []);
  if (!client) client = createTmApi(getHass);
  const isAdmin = getHass()?.user?.is_admin === true;
  const past = React.createElement(TimeMachineView, { api: client, isAdmin, jump: REGISTRY_JUMP, router });
  return React.createElement(LogTab, { api: isAdmin ? log : null, past, start });
}

registerEnterpriseTab({
  id: TAB_ID,
  title: 'Protokoll',
  order: TAB_ORDER,
  component: TimeMachineTab,
  isAvailable: () => getHass() !== null,
});
