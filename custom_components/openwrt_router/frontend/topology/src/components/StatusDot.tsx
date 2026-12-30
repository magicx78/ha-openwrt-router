import React from 'react';
import { NodeStatus } from '../types';

/** `named`: say the state to a screen reader; leave it out next to a text that says it. */
export function StatusDot({ status, named }: { status: NodeStatus; named?: boolean }) {
  return <span className={`status-dot ${status}`} {...(named ? { role: 'img', 'aria-label': statusLabel(status), title: statusLabel(status) } : {})} />;
}

export function statusLabel(status: NodeStatus): string {
  return status === 'online' ? 'Online' : status === 'warning' ? 'Warnung' : 'Offline';
}
