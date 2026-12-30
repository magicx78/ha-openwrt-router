/**
 * PanelRoot — shows the panel as "Einfach" or "Experte" and remembers which.
 * The switch changes the display only; rights are checked by the backend.
 */

import React, { useCallback, useEffect, useState } from 'react';
import type { TopologyData } from '../types';
import type { IntelApi } from '../api';
import type { WeeklyApi } from '../weekly/weeklyApi';
import type { VpnApi } from '../vpn/vpnApi';
import type { WifiPassApi } from '../wifipass/wifiPassApi';
import type { DhcpApi } from '../dhcp/dhcpApi';
import { DhcpProvider } from '../dhcp/FixedAddress';
import type { ReplaceApi } from '../replace/replaceApi';
import type { FirmwareApi } from '../firmware/firmwareApi';
import type { UsageApi } from '../usage/usageApi';
import type { HealApi } from '../healing/healApi';
import type { TuneApi } from '../wifitune/tuneModel';
import type { ConfigApi } from '../enterprise/config/configTypes';
import type { LinksApi } from '../links/linksModel';
import type { ChoiceApi } from '../choice/choiceModel';
import type { TroubleApi } from '../trouble/troubleModel';
import type { PlacementApi } from '../placement/placementApi';
import type { HelpApi } from '../helpcheck/helpModel';
import type { NightApi } from '../nightrest/nightApi';
import type { SheetApi } from '../emergency/sheetApi';
import type { NewApi } from '../newcomers/newApi';
import type { NewFocus } from '../newcomers/newModel';
import type { WhatIfApi } from '../whatif/whatifModel';
import type { ChangeApi } from '../changes/changeApi';
import type { LogApi } from '../log/logApi';
import type { VacationApi } from '../vacation/vacationApi';
import type { RecordApi } from '../records/recordApi';
import { RecordProvider } from '../records/RecordForm';
import type { SidebarTab } from '../components/Sidebar';
import type { LoadInternetLog } from '../internetlog/ilTypes';
import { TopologyView } from '../TopologyView';
import { SimpleView } from './SimpleView';
import type { GuestApi } from './guestApi';
import type { PauseApi } from '../pause/pauseApi';
import type { LayoutApi } from '../routercard/layoutApi';
import { initialViewMode, needsFirstChoice, saveViewMode, type ViewMode } from './viewMode';
import { FirstChoice } from './FirstChoice';
import type { FirewallApi } from '../firewall/firewallApi';
import type { OpeningsApi } from '../openings/openingsApi';
import type { SecurityCardApi } from '../enterprise/security/SecurityCard';
import { GlossaryProvider } from '../glossary/Glossary';
import type { ExpertSection, ExpertTarget } from './expertTargets';
import { openEnterpriseTab } from '../enterprise/registry';

interface Props {
  data: TopologyData;
  intel?: IntelApi;
  guest?: GuestApi;
  pause?: PauseApi;
  layout?: LayoutApi;
  internetLog?: LoadInternetLog;
  weekly?: WeeklyApi;
  vpn?: VpnApi;
  openings?: OpeningsApi;
  firewall?: FirewallApi;
  security?: SecurityCardApi;
  wifiPass?: WifiPassApi;
  /** Addresses (DHCP); its parts show themselves to administrators only. */
  dhcp?: DhcpApi;
  replace?: ReplaceApi;
  firmware?: FirmwareApi;
  usage?: UsageApi;
  heal?: HealApi;
  tune?: TuneApi;
  /** Router backups; handed over for administrators only. */
  backups?: ConfigApi;
  links?: LinksApi;
  choice?: ChoiceApi;
  trouble?: TroubleApi;
  help?: HelpApi;
  /** Wi-Fi night rest; absent in tests. */
  night?: NightApi;
  /** Printed emergency sheet; absent in tests. */
  sheet?: SheetApi;
  /** New devices; handed over for administrators only. */
  newDevices?: NewApi;
  /** A message about a new device was tapped: "Einfach" opens there, the saved choice stays. */
  newFocus?: NewFocus | null;
  whatIf?: WhatIfApi;
  /** Changes with their way back; handed over for administrators only. */
  changes?: ChangeApi;
  /** The log; administrators only. */
  log?: LogApi;
  /** Holiday mode; absent in tests. */
  vacation?: VacationApi;
  /** Names and notes of the devices; absent in tests. */
  records?: RecordApi;
  /** Help with placing the routers; administrators only. */
  placement?: PlacementApi;
  /** Decides only which view a browser without a saved choice starts with. */
  isAdmin: boolean;
  /** Where a dashboard card wants the panel to start; the browser's saved choice stays as it is. */
  start?: { view: ViewMode; tab: SidebarTab } | null;
  /** Home Assistant's language, for the explanations of technical terms. */
  language?: string;
}

export function PanelRoot({ data, intel, guest, pause, layout, internetLog, weekly, openings, firewall, security, vpn, wifiPass, dhcp, replace, firmware, usage, heal, tune, records, backups, links, choice, trouble, placement, help, night, sheet, newDevices, newFocus = null, whatIf, changes, log, vacation, isAdmin, start, language }: Props) {
  const [view, setView] = useState<ViewMode>(() => newFocus ? 'simple' : start?.view ?? initialViewMode(isAdmin));
  const [startTab, setStartTab] = useState<SidebarTab>(start?.tab ?? 'topology');
  const [section, setSection] = useState<ExpertSection | undefined>();
  const [jumped, setJumped] = useState(false);
  const [asking, setAsking] = useState(() => needsFirstChoice(isAdmin, !!start || !!newFocus));

  useEffect(() => {
    if (!newFocus) return;
    setAsking(false);
    setView('simple');
  }, [newFocus]);

  const onViewChange = useCallback((next: ViewMode) => {
    saveViewMode(next);
    setAsking(false);
    setStartTab('topology');
    setSection(undefined);
    setJumped(false);
    setView(next);
  }, []);
  // A look at one topic is no choice of a view: nothing is saved.
  const openExpert = useCallback((target: ExpertTarget) => {
    if (target.module) openEnterpriseTab({ tab: target.module, objectType: null, objectId: null, versionId: null, routerId: null, fresh: true });
    setStartTab(target.tab);
    setSection(target.section);
    setJumped(true);
    setView('expert');
  }, []);

  return (
    <GlossaryProvider language={language}>
      <RecordProvider value={records}>
      <DhcpProvider value={dhcp}>
      {asking ? (
        <FirstChoice onChoose={onViewChange} />
      ) : view === 'simple' ? (
        <SimpleView data={data} guest={guest} pause={pause} internetLog={internetLog} weekly={weekly} vpn={vpn} openings={openings} firewall={firewall} security={security} wifiPass={wifiPass} dhcp={dhcp} replace={replace} firmware={firmware} usage={usage} heal={heal} tune={tune} backups={backups} links={links} choice={choice} trouble={trouble} placement={placement} help={help} night={night} sheet={sheet} newDevices={newDevices} newFocus={newFocus} whatIf={whatIf} changes={changes} log={log} vacation={vacation} onViewChange={onViewChange} onOpenExpert={openExpert} />
      ) : (
        <TopologyView data={data} intel={intel} pause={pause} layout={layout} internetLog={internetLog} initialTab={startTab} initialSection={section} jumped={jumped} onViewChange={onViewChange} />
      )}
      </DhcpProvider>
      </RecordProvider>
    </GlossaryProvider>
  );
}
