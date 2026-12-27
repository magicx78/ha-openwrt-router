/** SecurityBadge — open Security Center hints on a router or client; opens the tab "Security Center". */

import React from 'react';
import type { SecurityHintCounts } from '../types';

export function securityBadgeText(hints: SecurityHintCounts): string {
  const n = hints.critical + hints.warning;
  return `${n} ${n === 1 ? 'offener Sicherheitshinweis' : 'offene Sicherheitshinweise'}`;
}

export function SecurityBadge({ hints, onOpen }: { hints?: SecurityHintCounts; onOpen?: () => void }) {
  if (!hints) return null;
  const n = hints.critical + hints.warning;
  const cls = `incident-badge incident-badge--${hints.critical > 0 ? 'critical' : 'warning'} security-badge`;
  const text = securityBadgeText(hints);
  const body = <><ShieldGlyph /><span aria-hidden="true">{n}</span></>;
  if (!onOpen) return <span className={cls} role="img" aria-label={text} title={text}>{body}</span>;
  const title = `${text}: Security Center öffnen`;
  return (
    <button type="button" className={cls} title={title} aria-label={title}
      onClick={e => { e.stopPropagation(); onOpen(); }} onDoubleClick={e => e.stopPropagation()}>
      {body}
    </button>
  );
}

export function ShieldGlyph() {
  return (
    <svg viewBox="0 0 12 14" width="9" height="11" aria-hidden="true">
      <path d="M6 1l5 2v4c0 3-2 5-5 6-3-1-5-3-5-6V3z" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
    </svg>
  );
}
