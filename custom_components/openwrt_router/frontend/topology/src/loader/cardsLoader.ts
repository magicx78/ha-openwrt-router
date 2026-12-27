/**
 * cardsLoader.ts — dist/router-cards-loader.js, the small module Home Assistant
 * loads on every page. It asks for the language of the user's profile and loads
 * the dashboard cards in German or English. A card cannot change its language
 * once defined, so a new language in the profile shows after a page reload.
 */

import { bundleUrl, langOf } from './language';

interface Hass {
  language?: string;
  callWS?<T>(message: Record<string, unknown>): Promise<T>;
}

const wait = (ms: number): Promise<undefined> => new Promise(resolve => setTimeout(resolve, ms));

/** The app's `hass` once it is connected; undefined on pages without it (e.g. Cast). */
async function readHass(): Promise<Hass | undefined> {
  for (let i = 0; i < 100; i += 1) {
    const { hass } = (document.querySelector('home-assistant') ?? {}) as { hass?: Hass };
    if (hass?.callWS) return hass;
    await wait(50);
  }
  return undefined;
}

/** In a new browser `hass.language` is the browser's language at first: ask for the profile. */
async function readLanguage(): Promise<string | undefined> {
  const hass = await readHass();
  const saved = await Promise.race([
    hass?.callWS?.<{ value?: { language?: string } | null }>({ type: 'frontend/get_user_data', key: 'language' }).catch(() => undefined),
    wait(3000),
  ]);
  return saved?.value?.language || hass?.language;
}

void readLanguage().then(language => import(/* @vite-ignore */ bundleUrl('router-cards', langOf(language))));
