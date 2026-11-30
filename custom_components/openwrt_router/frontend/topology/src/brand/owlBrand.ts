/**
 * owlBrand.ts — the IoT OWL brand (owl-brand 1.0.0) for the panel.
 *
 * Two inputs from the unchanged copy of the brand template in
 * frontend/owl-brand/ (see VERSION there), read at build time through the
 * virtual modules of vite.config.ts (src/brand/scopeTokens.ts):
 *   - "virtual:owl-tokens": tokens/owl-tokens.css, its :root block moved to
 *     .owl-scope (the panel lives in Home Assistant's shadow DOM, where :root
 *     matches nothing; the panel element and the dev container carry the
 *     class). A token file without :root fails the build (review of PR #94:
 *     the first build shipped the tokens unscoped).
 *   - "virtual:owl-font-faces": fonts/fonts.css without comments, url(./…)
 *     untouched. Chrome ignores @font-face inside a shadow root, so the rules
 *     go into document.head, once, with absolute URLs of the woff2 files the
 *     integration serves itself (no CDN). Only the blocks of files shipped in
 *     frontend/owl-brand/fonts/ are used (latin subsets of the weights used).
 */

import tokensCss from 'virtual:owl-tokens';
import fontsCss from 'virtual:owl-font-faces';
import themeCss from './owl-theme.css?inline';
import { OWL_SCOPE_CLASS } from './scopeTokens';

export { OWL_SCOPE_CLASS, scopeTokens } from './scopeTokens';

/** The woff2 files shipped in frontend/owl-brand/fonts/ (latin only). */
export const OWL_FONT_FILES = [
  'barlow-latin-400.woff2',
  'barlow-latin-500.woff2',
  'barlow-latin-600.woff2',
  'syncopate-latin-700.woff2',
  'jetbrains-mono-latin-variable.woff2',
] as const;

const FONT_STYLE_ID = 'openwrt-router-owl-fonts';

/** Brand tokens on .owl-scope, then the panel's theme layer (owl-theme.css). */
export function brandCss(): string {
  // scoped at build time; the check stays loud if a build ever skips it
  if (!tokensCss.startsWith(`.${OWL_SCOPE_CLASS} {`)) throw new Error('owl-brand: the brand tokens are not on .owl-scope');
  return `${tokensCss}\n${themeCss}`;
}

/** The @font-face blocks of the shipped files, with absolute URLs under `base`. */
export function fontFaceCss(base: string, css: string = fontsCss): string {
  const blocks = css.match(/@font-face\s*\{[^}]*\}/g) ?? [];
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
