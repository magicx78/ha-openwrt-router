/**
 * useSecondTap.ts — two quick taps at one place, and what lies there changed
 * with the first: the second tap was meant for what is gone, so it does nothing.
 * For a container that stays while its content gives way (a row, a tab).
 * Two taps on the same element (a tick set and taken back) pass as always.
 */

import { useRef } from 'react';

export const SECOND_TAP_MS = 500;
export const SECOND_TAP_PX = 24;

export interface Tap {
  target: unknown;
  x: number;
  y: number;
  at: number;
}

/** Was this tap meant for what lay there before? */
export function isSecondTap(before: Tap | null, now: Tap): boolean {
  return before !== null
    && now.at - before.at < SECOND_TAP_MS
    && Math.hypot(now.x - before.x, now.y - before.y) <= SECOND_TAP_PX
    && now.target !== before.target;
}

interface ClickEvent {
  target: unknown;
  clientX: number;
  clientY: number;
  detail: number;
  timeStamp: number;
  preventDefault(): void;
  stopPropagation(): void;
}

/** For `onClickCapture` of the container that stays. */
export function useSecondTap(): (e: ClickEvent) => void {
  const last = useRef<Tap | null>(null);
  return e => {
    if (e.detail === 0) return; // the keyboard: no place, and the focus says what is meant
    const tap = { target: e.target, x: e.clientX, y: e.clientY, at: e.timeStamp };
    if (isSecondTap(last.current, tap)) {
      e.preventDefault();
      e.stopPropagation();
      return;
    }
    last.current = tap;
  };
}
