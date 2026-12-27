/**
 * panelLoader.ts — dist/topology-panel.js, the module Home Assistant loads for
 * the panel. It defines <openwrt-topology-panel>, loads the bundle in the
 * language of the user's profile and puts that bundle's element inside. If the
 * language changes while the panel is open, the other bundle takes over.
 */

import { bundleUrl, langOf, type Lang } from './language';

const TAG = 'openwrt-topology-panel';

interface Hass { language?: string; locale?: { language?: string } }

class PanelLoader extends HTMLElement {
  // What Home Assistant hands to the panel, passed on as it is.
  private readonly values: Record<string, unknown> = {};
  private shown: Lang | null = null;
  private inner: HTMLElement | null = null;

  connectedCallback(): void {
    this.style.display = 'block';
    this.style.height = '100%';
  }

  set hass(hass: Hass | undefined) {
    this.pass('hass', hass);
    if (!hass) return;
    const lang = langOf(hass.locale?.language ?? hass.language);
    if (lang !== this.shown) void this.show(lang);
  }

  get hass(): Hass | undefined { return this.values.hass as Hass | undefined; }
  set narrow(value: unknown) { this.pass('narrow', value); }
  set route(value: unknown) { this.pass('route', value); }
  set panel(value: unknown) { this.pass('panel', value); }
  /** Not from Home Assistant: where the dashboard card wants the panel to start. */
  set start(value: unknown) { this.pass('start', value); }

  private pass(name: string, value: unknown): void {
    this.values[name] = value;
    if (this.inner) Object.assign(this.inner, { [name]: value });
  }

  private async show(lang: Lang): Promise<void> {
    this.shown = lang;
    try {
      await import(/* @vite-ignore */ bundleUrl('topology-bundle', lang));
    } catch (err) {
      if (this.shown !== lang) return;
      console.error('OpenWrt panel: bundle not loaded', err);
      this.shown = null; // the next update from Home Assistant tries again
      if (!this.inner) this.textContent = lang === 'de' ? 'Das Panel konnte nicht geladen werden. Bitte die Seite neu laden.' : 'The panel could not be loaded. Please reload the page.';
      return;
    }
    if (this.shown !== lang) return; // changed again while loading
    this.inner = Object.assign(document.createElement(`${TAG}-${lang}`), this.values);
    this.replaceChildren(this.inner);
  }
}

if (!customElements.get(TAG)) customElements.define(TAG, PanelLoader);
