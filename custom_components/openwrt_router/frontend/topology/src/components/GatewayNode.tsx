import React from 'react';
import { Gateway, PortStat } from '../types';
import { useStatusFlash } from '../useStatusFlash';
import { RouterCard } from '../routercard/RouterCard';
import { gatewayCardModel } from '../routercard/routerCardModel';

interface Props {
  gateway: Gateway;
  selected: boolean;
  dimmed: boolean;
  onSelect: () => void;
  onHover: (id: string | null) => void;
  onContextMenu?: (x: number, y: number) => void;
  onDoubleClick?: () => void;
  /** Clients on the gateway itself; undefined = unknown ("–"). */
  clientCount?: number;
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

export function computeHealth(cpu?: number, mem?: number, signalDbm?: number): 'ok' | 'caution' | 'warning' | 'critical' {
  const c = cpu ?? 0;
  const m = mem ?? 0;
  if (c > 80 || m > 85) return 'critical';
  if (c > 60 || m > 70) return 'warning';
  if (c > 40 || m > 55) return 'caution';
  if (signalDbm != null && signalDbm < -80) return 'warning';
  if (signalDbm != null && signalDbm < -72) return 'caution';
  return 'ok';
}

/** The gateway as a router card (routercard/RouterCard.tsx), same card as every access point. */
export function GatewayNode({
  gateway, selected, dimmed, onSelect, onHover, onContextMenu, onDoubleClick, clientCount,
  vlanMode, healthMode, onSelectPort, onOpenDiagnose, onOpenSecurity, highlightedPorts, onTopology, onDragStart, onDragKey,
}: Props) {
  const flashing = useStatusFlash(gateway.status);
  const health = healthMode ? computeHealth(gateway.cpuLoad, gateway.memUsage) : undefined;
  // Gateway hosts all VLANs — no single "primary", use the first VLAN for the accent
  const firstVlan = vlanMode && (gateway.vlans ?? []).length > 0 ? gateway.vlans![0].id : undefined;
  return (
    <RouterCard
      card={gatewayCardModel(gateway, clientCount ?? null)}
      selected={selected}
      dimmed={dimmed}
      flashing={flashing}
      extraClass="gateway-card"
      dataAttrs={{ 'data-vlan': firstVlan, 'data-health': health }}
      incidents={gateway.incidents}
      securityHints={gateway.securityHints}
      onOpenSecurity={onOpenSecurity}
      highlightedPorts={highlightedPorts}
      onSelect={onSelect}
      onHover={onHover}
      onContextMenu={onContextMenu}
      onDoubleClick={onDoubleClick}
      onSelectPort={onSelectPort}
      onOpenDiagnose={onOpenDiagnose}
      onTopology={onTopology}
      onDragStart={onDragStart}
      onDragKey={onDragKey}
    />
  );
}
