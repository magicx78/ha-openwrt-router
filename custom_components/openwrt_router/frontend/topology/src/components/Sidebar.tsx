import React, { useEffect, useRef } from 'react';
import { observeRowWidth, revealInRow } from '../utils/revealInRow';
import {
  IconTopology,
  IconDevices,
  IconClients,
  IconAlerts,
  IconTraffic,
  IconSettings,
  IconChevronLeft,
  IconChevronRight,
  IconCompare,
  IconWiring,
  IconDiagnose,
  IconEnterprise,
} from './Icons';

export type SidebarTab = 'topology' | 'devices' | 'clients' | 'traffic' | 'alerts' | 'diagnose' | 'compare' | 'wiring' | 'enterprise' | 'settings';

interface NavItem {
  id: SidebarTab;
  label: string;
  Icon: React.FC<{ size?: number; className?: string }>;
  badge?: number;
}

interface Props {
  open: boolean;
  activeTab: SidebarTab;
  warningCount: number;
  /** Open root incidents (critical + warning) from the snapshot (P7); undefined hides the tab badge. */
  diagnoseCount?: number;
  /** False hides the Diagnose tab (network intelligence not running). */
  showDiagnose?: boolean;
  /** False hides the Enterprise tab (no module registered). */
  showEnterprise?: boolean;
  onToggle: () => void;
  onTabChange: (tab: SidebarTab) => void;
}

export function Sidebar({ open, activeTab, warningCount, diagnoseCount, showDiagnose = true, showEnterprise = false, onToggle, onTabChange }: Props) {
  const items: NavItem[] = [
    { id: 'topology', label: 'Topologie',  Icon: IconTopology },
    { id: 'devices',  label: 'Geräte',     Icon: IconDevices },
    { id: 'wiring',   label: 'Verkabelung', Icon: IconWiring },
    { id: 'clients',  label: 'Clients',    Icon: IconClients },
    { id: 'traffic',  label: 'Traffic',    Icon: IconTraffic },
    { id: 'alerts',   label: 'Alarme',     Icon: IconAlerts,  badge: warningCount > 0 ? warningCount : undefined },
    ...(showDiagnose
      ? [{ id: 'diagnose' as const, label: 'Diagnose', Icon: IconDiagnose, badge: diagnoseCount && diagnoseCount > 0 ? diagnoseCount : undefined }]
      : []),
    { id: 'compare',  label: 'Vergleich',  Icon: IconCompare },
    ...(showEnterprise ? [{ id: 'enterprise' as const, label: 'Enterprise', Icon: IconEnterprise }] : []),
    { id: 'settings', label: 'Einst.',     Icon: IconSettings },
  ];

  // Phone tab bar (up to 480 px) scrolls below 440 px (1.59.11): keep the
  // active tab on screen, instantly on the first render, smoothly on a
  // change. A no-op where the bar fits or is the desktop column.
  const navRef = useRef<HTMLElement | null>(null);
  const revealed = useRef(false);
  useEffect(() => {
    const nav = navRef.current;
    const item = nav?.querySelector<HTMLElement>('.sidebar-item.active') ?? null;
    revealInRow(nav, item, revealed.current);
    revealed.current = true;
  }, [activeTab, items.length]);
  // Rotation / resize (column above 480 px <-> bottom bar): back into view,
  // without animation. The cleanup disconnects the observer.
  useEffect(() => observeRowWidth(
    navRef.current,
    () => revealInRow(navRef.current, navRef.current?.querySelector<HTMLElement>('.sidebar-item.active') ?? null, false),
  ), []);

  return (
    <div className={`topo-sidebar${open ? ' open' : ''}`}>
      {/* Toggle button */}
      <button className="sidebar-toggle" onClick={onToggle} title={open ? 'Einklappen' : 'Ausklappen'}>
        {open ? <IconChevronLeft size={16} /> : <IconChevronRight size={16} />}
      </button>

      {/* Navigation items */}
      <nav className="sidebar-nav" ref={navRef}>
        {items.map(({ id, label, Icon, badge }) => (
          <button
            key={id}
            className={`sidebar-item${activeTab === id ? ' active' : ''}`}
            title={!open ? label : undefined}
            aria-label={badge ? `${label} (${badge})` : label}
            onClick={() => onTabChange(id)}
          >
            <span
              className="sidebar-item__icon sidebar-item__icon-badge"
              data-count={badge ?? 0}
            >
              <Icon size={18} />
            </span>
            <span className="sidebar-item__label">{label}</span>
            {badge != null && badge > 0 && (
              <span className="sidebar-badge">{badge}</span>
            )}
          </button>
        ))}
      </nav>
    </div>
  );
}
