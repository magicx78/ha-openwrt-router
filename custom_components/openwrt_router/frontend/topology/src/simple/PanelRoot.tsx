/**
 * PanelRoot — shows the panel as "Einfach" or "Experte" and remembers which.
 * The switch changes the display only; rights are checked by the backend.
 */

import React, { useCallback, useState } from 'react';
import type { TopologyData } from '../types';
import type { IntelApi } from '../api';
import type { WeeklyApi } from '../weekly/weeklyApi';
import type { UsageApi } from '../usage/usageApi';
import type { HealApi } from '../healing/healApi';
import type { TuneApi } from '../wifitune/tuneModel';
import type { SidebarTab } from '../components/Sidebar';
import type { LoadInternetLog } from '../internetlog/ilTypes';
import { TopologyView } from '../TopologyView';
import { SimpleView } from './SimpleView';
import type { GuestApi } from './guestApi';
import { initialViewMode, saveViewMode, type ViewMode } from './viewMode';
import type { OpeningsApi } from '../openings/openingsApi';
import type { SecurityCardApi } from '../enterprise/security/SecurityCard';
import { GlossaryProvider } from '../glossary/Glossary';

interface Props {
  data: TopologyData;
  intel?: IntelApi;
  guest?: GuestApi;
  internetLog?: LoadInternetLog;
  weekly?: WeeklyApi;
  openings?: OpeningsApi;
  security?: SecurityCardApi;
  usage?: UsageApi;
  heal?: HealApi;
  tune?: TuneApi;
  /** Decides only which view a browser without a saved choice starts with. */
  isAdmin: boolean;
  /** Home Assistant's language, for the explanations of technical terms. */
  language?: string;
}

export function PanelRoot({ data, intel, guest, internetLog, weekly, openings, security, usage, heal, tune, isAdmin, language }: Props) {
  const [view, setView] = useState<ViewMode>(() => initialViewMode(isAdmin));
  const [startTab, setStartTab] = useState<SidebarTab>('topology');

  const change = useCallback((next: ViewMode, tab: SidebarTab = 'topology') => {
    saveViewMode(next);
    setStartTab(tab);
    setView(next);
  }, []);
  const onViewChange = useCallback((next: ViewMode) => change(next), [change]);

  return (
    <GlossaryProvider language={language}>
      {view === 'simple' ? (
        <SimpleView data={data} guest={guest} internetLog={internetLog} weekly={weekly} openings={openings} security={security} usage={usage} heal={heal} tune={tune} onViewChange={onViewChange} onOpenAlerts={() => change('expert', 'alerts')} />
      ) : (
        <TopologyView data={data} intel={intel} internetLog={internetLog} initialTab={startTab} onViewChange={onViewChange} />
      )}
    </GlossaryProvider>
  );
}
