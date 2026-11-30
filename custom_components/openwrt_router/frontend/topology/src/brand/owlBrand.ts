/**
 * owlBrand.ts — the IoT OWL brand (owl-brand 1.0.0) for the panel.
 *
 * Two inputs from the unchanged copy of the brand template in
 * frontend/owl-brand/ (see VERSION there), read at build time:
 *   - tokens/owl-tokens.css: the brand's CSS variables. The template puts
 *     them on :root; the panel lives in Home Assistant's shadow DOM, where
 *     :root matches nothing, so they are put on .owl-scope instead (the
 *     panel element and the dev container carry that class).
 *   - fonts/fonts.css: the template's @font-face rules. Chrome ignores
 *     @font-face inside a shadow root, so the rules go into document.head,
 *     once, with absolute URLs of the woff2 files the integration serves
 *     itself (no CDN, no Google Fonts). Only the blocks of files shipped in
 *     frontend/owl-brand/fonts/ are used (latin subsets of the weights the
 *     panel needs); everything else falls back to the next font of the stack.
 */

import tokensCss from '../../../owl-brand/tokens/owl-tokens.css?inline';
// ?raw, not ?inline: Vite would rewrite the url()s of files it can resolve
// (dev: /@fs paths; build: emitted or inlined fonts). Raw keeps url(./…).
import fontsCss from '../../../owl-brand/fonts/fonts.css?raw';
import themeCss from './owl-theme.css?inline';

/** The woff2 files shipped in frontend/owl-brand/fonts/ (latin only). */
export const OWL_FONT_FILES = [
  'barlow-latin-400.woff2',
  'barlow-latin-500.woff2',
  'barlow-latin-600.woff2',
  'syncopate-latin-700.woff2',
  'jetbrains-mono-latin-variable.woff2',
] as const;

/** Class that carries the brand tokens (panel element, dev container). */
export const OWL_SCOPE_CLASS = 'owl-scope';

const FONT_STYLE_ID = 'openwrt-router-owl-fonts';

/** Brand tokens on .owl-scope, then the panel's theme layer (owl-theme.css). */
export function brandCss(): string {
  return `${tokensCss.replace(':root {', `.${OWL_SCOPE_CLASS} {`)}\n${themeCss}`;
}

/** The @font-face blocks of the shipped files, with absolute URLs under `base`. */
export function fontFaceCss(base: string): string {
  const blocks = fontsCss.match(/@font-face\s*\{[^}]*\}/g) ?? [];
  return blocks
    .filter(b => OWL_FONT_FILES.some(f => b.includes(`url(./${f})`)))
    .map(b => b.replace(/url\(\.\/([\w.-]+\.woff2)\)/, (_m, f: string) => `url(${base}${f})`))
    .join('\n');
}

/**
 * Where the fonts are served. Production: frontend/owl-brand/fonts/ next to
 * frontend/dist/topology-bundle.js (the integration's static path serves the
 * whole frontend folder). Dev server: /owl-brand/fonts/ (vite.config.ts).
 */
function fontBase(): string {
  if (import.meta.env.DEV) return '/owl-brand/fonts/';
  const rel = '../owl-brand/fonts/';
  return new URL(rel, import.meta.url).href;
}

/** Adds the brand's @font-face rules to the document once. */
export function installBrandFonts(doc: Document = document): void {
  if (doc.getElementById(FONT_STYLE_ID)) return;
  const style = doc.createElement('style');
  style.id = FONT_STYLE_ID;
  style.textContent = fontFaceCss(fontBase());
  doc.head.appendChild(style);
}
