/**
 * index.ts — entry of dist/router-cards.js. Registers four dashboard cards:
 *   custom:openwrt-router-mini-card  the small one
 *   custom:openwrt-router-card       the page-filling one
 *   custom:openwrt-topology-card     the network as a map
 *   custom:openwrt-panel-card        the network panel itself, in a dashboard
 * The map has the name and the options of an older hand-installed card. The
 * dashboard loads its resources later, so this one normally comes first; the old
 * file then fails with "already been used", which only shows in the browser log.
 */

import { BaseCard } from './baseCard';
import { DashboardCard } from './dashboardCard';
import { MiniCard } from './miniCard';
import { PanelCard } from './panelCard';
import { TopologyCard } from './topologyCard';

const CARDS = [
  { type: 'openwrt-router-mini-card', cls: MiniCard, name: 'OpenWrt Router (klein)', description: 'Läuft alles? Internet, Router und Geräte auf einen Blick.' },
  { type: 'openwrt-router-card', cls: DashboardCard, name: 'OpenWrt Router (groß)', description: 'Eine ganze Seite zum Netzwerk mit Gerätesuche nach Name oder MAC-Adresse.' },
  { type: 'openwrt-topology-card', cls: TopologyCard, name: 'OpenWrt Netzwerk-Topologie', description: 'Wer hängt an wem? Internet, Router und Switch als Zeichnung, mit Kabel und WLAN.' },
  // No preview: it would load the whole panel in the card picker.
  { type: 'openwrt-panel-card', cls: PanelCard, name: 'OpenWrt Netzwerk-Panel', description: 'Das ganze Netzwerk-Panel in einem Dashboard, zum Beispiel für Bildschirmfotos.', preview: false },
];

const w = window as unknown as { customCards?: Array<Record<string, unknown>> };
w.customCards ??= [];

function register(): void {
  // See below: super() must reach the HTMLElement that Home Assistant installed.
  for (const base of [BaseCard, PanelCard]) Object.setPrototypeOf(base, window.HTMLElement);
  for (const { type, cls, name, description, preview = true } of CARDS) {
    if (customElements.get(type)) continue; // loaded twice (old and new URL after an update)
    customElements.define(type, cls);
    w.customCards!.push({ type, name, description, preview, documentationURL: 'https://github.com/magicx78/ha-openwrt-router/blob/main/docs/dashboard-cards.md' });
  }
}

// Home Assistant's app replaces window.customElements and window.HTMLElement
// (scoped registry polyfill) while it starts. This small file often wins the
// race; a card defined before that is unknown to the dashboard. So wait for the
// app's own element. The timeout is for pages without it (e.g. Cast).
void Promise.race([
  customElements.whenDefined('home-assistant'),
  new Promise(resolve => setTimeout(resolve, 5000)),
]).then(register);
