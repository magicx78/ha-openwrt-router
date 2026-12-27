/**
 * language.ts — which of the two bundles fits (docs/panel-language.md).
 * Only the loaders use it; esbuild copies it into both of them.
 */

export type Lang = 'de' | 'en';

/** German for a German Home Assistant, English otherwise (like the glossary). */
export const langOf = (language: string | null | undefined): Lang =>
  !language || /^de\b/i.test(language) ? 'de' : 'en';

/** "./name.js" or "./name.en.js" next to this loader, with the loader's ?v=. */
export const bundleUrl = (name: string, lang: Lang): string =>
  new URL(`./${name}${lang === 'en' ? '.en' : ''}.js${new URL(import.meta.url).search}`, import.meta.url).href;
