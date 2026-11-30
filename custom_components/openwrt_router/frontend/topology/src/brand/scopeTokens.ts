/**
 * scopeTokens.ts — moves the brand tokens from :root to the panel's scope
 * class. Used at build time by vite.config.ts ("virtual:owl-tokens"), so the
 * bundle carries ".owl-scope{…}" and a token file without a :root block fails
 * the build instead of shipping a panel without its brand (review of PR #94:
 * the first build minified the tokens to ":root{", a literal ":root {"
 * replace found nothing, and the shipped panel had no brand colours).
 * No imports: vite.config.ts and the tests load this file on their own.
 */

/** Class that carries the brand tokens (panel element, dev container). */
export const OWL_SCOPE_CLASS = 'owl-scope';

/**
 * The token block on .<cls> instead of :root (formatted or minified CSS).
 * Throws when there is no :root block, or a :root selector is left over:
 * unscoped tokens match nothing in Home Assistant's shadow root.
 */
export function scopeTokens(css: string, cls: string = OWL_SCOPE_CLASS): string {
  let moved = 0;
  const out = css.replace(/:root\s*\{/g, () => {
    moved += 1;
    return `.${cls} {`;
  });
  if (moved === 0 || /:root\b/.test(out)) {
    throw new Error('owl-brand: the token block on :root was not found; the panel would have no brand colours');
  }
  return out;
}

/** Source of the "virtual:owl-tokens" module: the token file without comments, scoped. */
export function tokensModuleSource(tokensFileText: string): string {
  return `export default ${JSON.stringify(scopeTokens(tokensFileText.replace(/\/\*[\s\S]*?\*\//g, '').trim()))};`;
}

/** Source of the "virtual:owl-font-faces" module: fonts.css without comments (url(./…) untouched). */
export function fontFacesModuleSource(fontsFileText: string): string {
  return `export default ${JSON.stringify(fontsFileText.replace(/\/\*[\s\S]*?\*\//g, ''))};`;
}
