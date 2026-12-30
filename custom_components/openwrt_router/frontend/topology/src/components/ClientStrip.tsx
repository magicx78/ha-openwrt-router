/**
 * ClientStrip — Compact row of client dots below each AP/Gateway node.
 *
 * Shows up to MAX_VISIBLE client dots. Each dot is color-coded by status
 * and carries a category icon. Hovering reveals a tooltip with client info.
 * Clicking opens the detail panel (via onSelect callback).
 */

import React, { useState } from 'react';
import { Client, DeviceCategory } from '../types';
import {
  IconSmartphone,
  IconLaptop,
  IconIoT,
  IconGuest,
  IconOther,
} from './Icons';
import { signalQualityText, signalText } from '../layout';
import { STALE_HINT } from '../utils/hints';
import { securityBadgeText, ShieldGlyph } from './SecurityBadge';
import { statusLabel } from './StatusDot';
import { hintOnFocus, pressable } from '../utils/pressable';

const MAX_VISIBLE = 8;

interface Props {
  clients: Client[];
  dimmed: boolean;
  onSelectClient: (client: Client) => void;
  vlanMode?: boolean;
  /** A search is running: every client shown is a hit and gets a ring. */
  searchHits?: boolean;
}

export function ClientStrip({ clients, dimmed, onSelectClient, vlanMode, searchHits }: Props) {
  const visible  = clients.slice(0, MAX_VISIBLE);
  const overflow = clients.length - MAX_VISIBLE;

  return (
    <div
      className="client-strip"
      style={{
        opacity:    dimmed ? 0.2 : 1,
        transition: 'opacity 0.2s ease',
      }}
    >
      {visible.map(client => (
        <ClientDot
          key={client.id}
          client={client}
          onSelect={() => onSelectClient(client)}
          vlanMode={vlanMode}
          hit={searchHits}
        />
      ))}
      {overflow > 0 && (
        <span className="client-dot-overflow">+{overflow}</span>
      )}
    </div>
  );
}

// ── Individual client dot ─────────────────────────────────────────────────

interface DotProps {
  client: Client;
  onSelect: () => void;
  vlanMode?: boolean;
  hit?: boolean;
}

function ClientDot({ client, onSelect, vlanMode, hit }: DotProps) {
  const [showTooltip, setShowTooltip] = useState(false);

  return (
    <div
      className={`client-dot ${client.status}${client.stale ? ' client-dot--stale' : ''}${hit ? ' client-dot--hit' : ''}`}
      data-vlan={vlanMode && client.vlanId != null ? client.vlanId : undefined}
      {...pressable(onSelect, { stop: true })}
      {...hintOnFocus(setShowTooltip)}
      aria-label={[client.name, statusLabel(client.status), client.securityHints && securityBadgeText(client.securityHints)].filter(Boolean).join(', ')}
      onMouseEnter={() => setShowTooltip(true)}
      onMouseLeave={() => setShowTooltip(false)}
    >
      <CategoryIcon category={client.category} />
      {client.securityHints && (
        <span className="client-dot__shield" role="img" aria-label={securityBadgeText(client.securityHints)}><ShieldGlyph /></span>
      )}
      {showTooltip && (
        <div className="client-tooltip">
          <div className="client-tooltip__name">{client.name}</div>
          <div className="client-tooltip__meta">
            {client.ip} · {client.band} · {signalText(client)}{client.signalKnown === false ? '' : ` (${signalQualityText(client.signal)})`}
          </div>
          {client.securityHints && <div className="client-tooltip__stale">{securityBadgeText(client.securityHints)}</div>}
          {client.stale && <div className="client-tooltip__stale">⚠ {STALE_HINT}</div>}
        </div>
      )}
    </div>
  );
}

function CategoryIcon({ category }: { category: DeviceCategory }) {
  switch (category) {
    case 'smartphone': return <IconSmartphone size={12} />;
    case 'laptop':     return <IconLaptop size={12} />;
    case 'iot':        return <IconIoT size={12} />;
    case 'guest':      return <IconGuest size={12} />;
    default:           return <IconOther size={12} />;
  }
}
