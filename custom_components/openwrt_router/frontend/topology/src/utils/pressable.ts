/**
 * pressable.ts — a row or dot that is not a <button> but acts like one.
 *
 * Spread it on the element: Tab reaches it, Enter and Space press it, and a
 * screen reader calls it a button. Use it only where nothing inside can be
 * pressed on its own; rows with their own buttons use `row-open` (controls.css).
 * `pressable.test.mjs` fails on a bare onClick on a div, span or SVG element.
 */

import type React from 'react';

export interface Pressable {
  role: 'button';
  tabIndex: 0;
  onClick: (e: React.MouseEvent) => void;
  onKeyDown: (e: React.KeyboardEvent) => void;
}

/** `stop`: the press must not reach the surface below (map, card). */
export function pressable(onPress: () => void, { stop = false }: { stop?: boolean } = {}): Pressable {
  return {
    role: 'button',
    tabIndex: 0,
    onClick: e => { if (stop) e.stopPropagation(); onPress(); },
    onKeyDown: e => {
      if (e.target !== e.currentTarget || (e.key !== 'Enter' && e.key !== ' ')) return;
      e.preventDefault(); // Space would scroll the list
      if (stop) e.stopPropagation();
      if (!e.repeat) onPress();
    },
  };
}

/** Shows a hover hint on keyboard focus too, but not after a tap or click. */
export function hintOnFocus(show: (visible: boolean) => void) {
  return {
    onFocus: (e: React.FocusEvent) => { if (e.currentTarget.matches(':focus-visible')) show(true); },
    onBlur: () => show(false),
  };
}
