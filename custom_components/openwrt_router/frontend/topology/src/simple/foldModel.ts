/**
 * foldModel.ts — what a line of "Einfach" says about the card behind it.
 * Pure functions, tested in simple.test.mjs.
 */

import type { Tone } from './simpleModel';

const TONES: readonly Tone[] = ['ok', 'warn', 'bad', 'unknown'];

/** Longest sentence shown on a line; the card itself has the full text. */
export const FOLD_STATUS_MAX = 90;

/** The tone in a class list like "simple-problem simple-tone--warn"; null without one. */
export function readTone(className: string): Tone | null {
  const found = /(?:^|\s)simple-tone--([a-z]+)(?:\s|$)/.exec(className)?.[1];
  return TONES.find(t => t === found) ?? null;
}

/** One line of text: blanks folded, cut at a word with "…" when too long. */
export function shortText(text: string, max: number = FOLD_STATUS_MAX): string {
  const flat = text.replace(/\s+/g, ' ').trim();
  if (flat.length <= max) return flat;
  const cut = flat.slice(0, max);
  const word = cut.lastIndexOf(' ');
  return `${(word > max / 2 ? cut.slice(0, word) : cut).trimEnd()}…`;
}

/** A line moves up under "Was ist los?" when its card warns. */
export function foldAttention(tone: Tone | null): boolean {
  return tone === 'warn' || tone === 'bad';
}

/** An open line stays where it was opened when its card starts or stops warning (orders as in simple.css). */
export function foldOrder(heldUp: boolean | null, attention: boolean): { order: number } | undefined {
  return heldUp === null || heldUp === attention ? undefined : { order: heldUp ? 1 : 4 };
}
