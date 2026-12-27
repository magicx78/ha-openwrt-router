/**
 * panelCard.ts — the network panel itself inside a dashboard view.
 *
 * Tools that take pictures of dashboards (for an AI assistant, a wall display)
 * cannot open the panel's own page. The card loads the panel's bundle only
 * when it is shown, so router-cards.js stays small.
 */

import type { HassLike } from '../api';
import { panelForm } from './configForm';
import { h } from './dom';
import { panelModuleUrl, panelStart, parsePanelConfig, type PanelConfig } from './panelView';

const TAG = 'openwrt-topology-panel';
type PanelElement = HTMLElement & { hass: HassLike; start: ReturnType<typeof panelStart> };

export class PanelCard extends HTMLElement {
  static getConfigForm = panelForm;
  static getStubConfig = () => ({ view: 'simple' });
  private config: PanelConfig | null = null;
  private hassObject: HassLike | null = null;
  private panel: PanelElement | null = null;
  private loading = false;
  private readonly root = this.attachShadow({ mode: 'open' });

  setConfig(raw: Record<string, unknown>): void {
    this.config = parsePanelConfig(raw); // throws → Home Assistant shows its error card
    this.panel = null;
    void this.show();
  }

  set hass(hass: HassLike) {
    this.hassObject = hass;
    if (this.panel) this.panel.hass = hass;
    else void this.show();
  }

  getCardSize(): number { return 12; }
  getGridOptions() { return { columns: 'full', rows: 'auto' }; }

  private message(text: string): void {
    this.root.replaceChildren(h('ha-card', { style: 'display:block;padding:16px' }, text));
  }

  private async show(): Promise<void> {
    if (!this.config || !this.hassObject || this.loading) return;
    if (!customElements.get(TAG)) {
      const url = panelModuleUrl(this.hassObject);
      if (!url) {
        this.message('Das Netzwerk-Panel ist für diesen Benutzer nicht freigegeben oder noch nicht geladen.');
        return;
      }
      this.loading = true;
      this.message('Netzwerk-Panel wird geladen …');
      try {
        await import(/* @vite-ignore */ url);
      } catch {
        this.message('Das Netzwerk-Panel konnte nicht geladen werden. Bitte die Seite neu laden.');
        return;
      } finally {
        this.loading = false;
      }
    }
    // The configuration or hass may have changed while the bundle was loading.
    const panel = document.createElement(TAG) as PanelElement;
    panel.start = panelStart(this.config);
    panel.hass = this.hassObject;
    this.panel = panel;
    const height = this.config.height ? `${this.config.height}px` : 'calc(100vh - 56px)';
    this.root.replaceChildren(
      h('style', null, `:host{display:block;height:${height}} openwrt-topology-panel .topo-app{height:${height};min-height:0;max-height:none}`),
      panel);
  }
}
