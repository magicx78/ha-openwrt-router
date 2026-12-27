/**
 * register.ts — hangs the Self-Healing Center ("Self-Healing") under
 * "Enterprise", after Network Diagnostics (30) and before WiFi Intelligence
 * (40); this tab is order 35. It adds no bottom-bar entry.
 *
 * Tab components get no props and no hass, so the panel binds its hass
 * getter once (main.tsx, constructor) via bindSelfHealingHass. The tab is
 * offered to every logged-in user: the backend decides what a reader may see
 * (administrators everything; everyone else the counts only while the panel
 * is open to all users, else 403). Non-administrators request the overview
 * only (the other routes answer them 403).
 *
 * The tab reads through shApi.ts (GET). Changes (mode, preflight, approve,
 * reject) go through shWriteApi.ts, and the tab offers them only when the
 * server reports the delivery latch open and an administrator with a login
 * session reads (shLogic.controlsAllowed).
 *
 * installSelfHealingMock is the dev-mode hook for ?selfhealingmock; main.tsx
 * calls it only behind import.meta.env.DEV, so a production build never takes
 * that path.
 */

import React from 'react';
import { registerEnterpriseTab } from '../registry';
import { createShApi } from './shApi.ts';
import { createShWriteApi } from './shWriteApi.ts';
import { TAB_ID, TAB_ORDER, TAB_TITLE } from './shLogic.ts';
import { langOf } from './shFlow.ts';
import type { ShApi, ShHass, ShWriteApi } from './shTypes';
import { SelfHealingView } from './SelfHealingView';
import { HealExpert } from '../../healing/HealExpert';
import type { HealApi } from '../../healing/healApi';

let getHass: () => ShHass | null = () => null;
let client: ShApi | null = null;
let writer: ShWriteApi | null = null;
let heal: HealApi | null = null;

/** The one choice of docs section 19 (the same client as the card in "Einfach"). */
export function installHealApi(api: HealApi): void {
  heal = api;
}

/** Called once by the panel with a getter of its current hass object. */
export function bindSelfHealingHass(getter: () => ShHass | null): void {
  getHass = getter;
  client = createShApi(getter);
  writer = createShWriteApi(getter);
}

/** Dev only: replace hass and client by the mock (see shMock.ts). */
export function installSelfHealingMock(getter: () => ShHass | null, api: ShApi, writeApi: ShWriteApi | null = null): void {
  getHass = getter;
  client = api;
  writer = writeApi;
}

function SelfHealingTab() {
  if (!client) client = createShApi(getHass);
  if (!writer) writer = createShWriteApi(getHass);
  const hass = getHass();
  return React.createElement(SelfHealingView, {
    api: client, writeApi: writer, isAdmin: hass?.user?.is_admin === true,
    automation: heal ? React.createElement(HealExpert, { api: heal }) : null,
    // the notice of a refused step follows Home Assistant's language (German or English)
    lang: langOf(hass?.locale?.language ?? hass?.language),
  });
}

registerEnterpriseTab({
  id: TAB_ID,
  title: TAB_TITLE,
  order: TAB_ORDER,
  component: SelfHealingTab,
  isAvailable: () => getHass() !== null,
});
