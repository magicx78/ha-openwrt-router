// Test helper (node:test, no dependencies): every text colour declared in the
// panel's stylesheets, resolved against the brand variables, with its worst
// contrast on the panel's surfaces (or on the rule's own tinted background).
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SURFACES, VARS, over, ratio, raw, rgba } from './brandColors.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const SRC = join(here, '..');
const walk = dir => readdirSync(dir).flatMap(n => {
  const p = join(dir, n);
  return statSync(p).isDirectory() ? walk(p) : [p];
});
export const PANEL_CSS_FILES = walk(SRC).filter(f => f.endsWith('.css'));
const noComments = s => s.replace(/\/\*[\s\S]*?\*\//g, '');

/** [r, g, b, a] of a CSS colour value, or null when it is not a plain colour. */
export function parseColour(value) {
  let v = value.trim().replace(/\s*!important$/, '');
  let m = /^var\((--[\w-]+)\)$/.exec(v);
  if (m) {
    if (!VARS.has(m[1])) return null;
    v = raw(m[1]);
  }
  v = v.replace(/var\((--[\w-]+)\)/g, (_s, n) => (VARS.has(n) ? raw(n) : _s));
  m = /^#([0-9a-f]{6})$/i.exec(v);
  if (m) return [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16)).concat(1);
  m = /^rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\s*\)$/.exec(v);
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
  return null;
}

/** All rules of a stylesheet as { selector, body } (innermost blocks, @media unwrapped). */
export function rules(css) {
  const out = [];
  for (const m of noComments(css).matchAll(/([^{}]+)\{([^{}]*)\}/g)) out.push({ selector: m[1].trim(), body: m[2] });
  return out;
}

const decl = (body, prop) => {
  const m = new RegExp(`(?:^|;|\\s)${prop}\\s*:\\s*([^;]+)`).exec(body);
  return m ? m[1].trim() : null;
};

/** Worst contrast of every `color:` (and SVG text `fill:`) on the panel surfaces. */
export function textColours() {
  const res = [];
  for (const f of PANEL_CSS_FILES) {
    for (const { selector, body } of rules(readFileSync(f, 'utf8'))) {
      const isSvgText = /label|text|__ts|__value/.test(selector) && !/-bg\b/.test(selector) && decl(body, 'fill');
      const value = decl(body, 'color') ?? (isSvgText ? decl(body, 'fill') : null);
      if (!value) continue;
      const colour = parseColour(value);
      if (!colour) continue;
      // opacity on the same rule fades the text with its background
      const opacity = Number(decl(body, 'opacity') ?? 1);
      const fg = [colour[0], colour[1], colour[2], colour[3] * opacity];
      // --fill: a slanted button or switch draws its background in ::before (controls.css)
      const bgValue = decl(body, '--fill') ?? decl(body, 'background') ?? decl(body, 'background-color');
      const tint = bgValue ? parseColour(bgValue) : null;
      let worst = Infinity;
      for (const s of SURFACES) {
        let base = over(rgba(s), rgba('--bg').slice(0, 3));
        if (tint) base = over([tint[0], tint[1], tint[2], tint[3] * opacity], base);
        worst = Math.min(worst, ratio(over(fg, base), base));
      }
      res.push({ file: relative(SRC, f), selector, value, contrast: worst });
    }
  }
  return res;
}
