import React from 'react';
import { meanSignal } from '../layout';
import { AccessPoint, Client, PortStat } from '../types';
import { computeHealth } from './GatewayNode';
import { useStatusFlash } from '../useStatusFlash';
import { RouterCard } from '../routercard/RouterCard';
import { apCardModel } from '../routercard/routerCardModel';

interface Props {
  ap: AccessPoint;
  clients: Client[];
  selected: boolean;
  dimmed: boolean;
  expanded?: boolean;
  onSelect: () => void;
  onHover: (id: string | null) => void;
  onContextMenu?: (x: number, y: number) => void;
  onDoubleClick?: () => void;
  onToggleExpand?: () => void;
  heatmap?: boolean;
  vlanMode?: boolean;
  healthMode?: boolean;
  onSelectPort?: (port: PortStat) => void;
  /** Click on the warning symbol: open the Diagnose tab for this router (P7). */
  onOpenDiagnose?: () => void;
  /** Click on the shield: open the Security Center. */
  onOpenSecurity?: () => void;
  /** Ports whose cable is highlighted (lower-case names). */
  highlightedPorts?: ReadonlySet<string>;
  onTopology?: () => void;
  onDragStart?: (e: React.PointerEvent<HTMLElement>) => void;
  onDragKey?: (e: React.KeyboardEvent<HTMLElement>) => void;
}

function avgSignalDbm(clients: Client[]): number | null {
  return meanSignal(clients);
}

export type HeatmapLevel = 'excellent' | 'good' | 'fair' | 'poor' | 'offline';

export function heatmapLevel(dbm: number | null, uplinkSignal: number, offline: boolean): HeatmapLevel {
  if (offline) return 'offline';
  const sig = dbm ?? uplinkSignal;
  if (sig >= -65) return 'excellent';
  if (sig >= -75) return 'good';
  if (sig >= -80) return 'fair';
  return 'poor';
}

/** An access point as a router card: the same card as the gateway (routercard/RouterCard.tsx). */
export function APNode({
  ap, clients, selected, dimmed, expanded, onSelect, onHover, onContextMenu, onDoubleClick, onToggleExpand,
  heatmap, vlanMode, healthMode, onSelectPort, onOpenDiagnose, onOpenSecurity, highlightedPorts, onTopology, onDragStart, onDragKey,
}: Props) {
  const flashing = useStatusFlash(ap.status);
  const avg = ap.status !== 'offline' ? avgSignalDbm(clients) : null;
  const hmLevel = heatmap ? heatmapLevel(avg, ap.backhaulSignal, ap.status === 'offline') : undefined;
  const vlanAttr = vlanMode && ap.primaryVlanId != null ? ap.primaryVlanId : undefined;
  const health = healthMode ? computeHealth(ap.cpuLoad, ap.memUsage, ap.backhaulSignal) : undefined;
  return (
    <RouterCard
      card={apCardModel(ap)}
      selected={selected}
      dimmed={dimmed}
      flashing={flashing}
      extraClass={`ap-card ap-card--${ap.uplinkType}`}
      dataAttrs={{ 'data-vlan': vlanAttr, 'data-health': health, 'data-heatmap': hmLevel }}
      incidents={ap.incidents}
      securityHints={ap.securityHints}
      onOpenSecurity={onOpenSecurity}
      highlightedPorts={highlightedPorts}
      onSelect={onSelect}
      onHover={onHover}
      onContextMenu={onContextMenu}
      onDoubleClick={onDoubleClick}
      onSelectPort={onSelectPort}
      onOpenDiagnose={onOpenDiagnose}
      onTopology={onTopology}
      onToggleClients={onToggleExpand}
      clientsExpanded={expanded}
      onDragStart={onDragStart}
      onDragKey={onDragKey}
    />
  );
}
