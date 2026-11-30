// Test helper (node:test, no dependencies): resolves the panel's colour
// variables from the brand tokens (frontend/owl-brand/tokens/owl-tokens.css)
// and the theme layer (brand/owl-theme.css) and computes WCAG 2.x contrast.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
export const TOKENS_CSS = readFileSync(join(here, '../../../owl-brand/tokens/owl-tokens.css'), 'utf8');
export const THEME_CSS = readFileSync(join(here, 'owl-theme.css'), 'utf8');

/** All custom property declarations of the token file and the theme's variable blocks (later wins). */
function declarations() {
  const vars = new Map();
  const blocks = [TOKENS_CSS, ...[...THEME_CSS.matchAll(/(?:^|\n)(?:\.owl-scope|\.topo-app,\n\.owl-scope) \{([^}]*)\}/g)].map(m => m[1])];
  for (const block of blocks) {
    const body = block.replace(/\/\*[\s\S]*?\*\//g, '');
    for (const m of body.matchAll(/(--[\w-]+):\s*([^;]+);/g)) vars.set(m[1], m[2].trim());
  }
  return vars;
}
export const VARS = declarations();

/** The raw value of a variable after var() substitution. */
export function raw(name, seen = new Set()) {
  assertVar(name);
  if (seen.has(name)) throw new Error(`cycle at ${name}`);
  seen.add(name);
  return VARS.get(name).replace(/var\((--[\w-]+)\)/g, (_m, n) => raw(n, new Set(seen)));
}
function assertVar(name) {
  if (!VARS.has(name)) throw new Error(`unknown variable ${name}`);
}

/** [r, g, b, a] of a colour variable. */
export function rgba(name) {
  const v = raw(name);
  let m = /^#([0-9a-f]{6})$/i.exec(v);
  if (m) return [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16)).concat(1);
  m = /^rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\s*\)$/.exec(v);
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
  throw new Error(`${name} is not a colour: ${v}`);
}

const lin = c => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
export const luminance = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
/** Colour fg (with alpha) over an opaque background. */
export const over = ([r, g, b, a], bg) => [r, g, b].map((c, i) => c * a + bg[i] * (1 - a));
export function ratio(fg, bg) {
  const [x, y] = [luminance(fg), luminance(bg)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}
/** Contrast of variable `fgName` on variable `bgName` (the background composited over --bg). */
export function contrast(fgName, bgName) {
  const base = rgba('--bg');
  const bg = over(rgba(bgName), base.slice(0, 3));
  return ratio(over(rgba(fgName), bg), bg);
}

/** The opaque surfaces text sits on in the panel. */
export const SURFACES = ['--bg', '--bg2', '--surface', '--surface-raised', '--surface-hover'];
