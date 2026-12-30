/** panelView.ts — options of the panel card and where the panel's bundle lies (no DOM here). */

/** `<tab>` of the sidebar, or `enterprise/<module>`: ids of SidebarTab and of the registered modules. */
export const PANEL_TABS: Record<string, string> = {
  topology: 'Topologie', devices: 'Geräte', clients: 'Clients', traffic: 'Traffic', alerts: 'Alarme',
  diagnose: 'Diagnose', compare: 'Vergleich', wiring: 'Verkabelung', settings: 'Einstellungen',
  'enterprise/config': 'Configuration Manager', 'enterprise/security': 'Security Center',
  'enterprise/diagnostics': 'Netzwerkdiagnose', 'enterprise/wifi': 'WiFi Intelligence',
  'enterprise/wifitune': 'WLAN-Abstimmung', 'enterprise/placement': 'Aufstellen', 'enterprise/nightrest': 'WLAN-Nachtruhe', 'enterprise/whatif': 'Was wäre, wenn', 'enterprise/changes': 'Änderungen', 'enterprise/vacation': 'Urlaubsmodus', 'enterprise/traffic': 'Traffic Analytics',
  'enterprise/timemachine': 'Protokoll', 'enterprise/selfhealing': 'Selbstheilung',
  'enterprise/weekly': 'Wochenbericht', 'enterprise/vpn': 'VPN & DynDNS', 'enterprise/openings': 'Portfreigaben', 'enterprise/firewall': 'Firewall',
  'enterprise/firmware': 'Updates', 'enterprise/wifipass': 'WLAN-Passwort', 'enterprise/newdevices': 'Neue Geräte', 'enterprise/dhcp': 'Adressen (DHCP)', 'enterprise/replace': 'Router ersetzen',
};

export interface PanelConfig { view: 'simple' | 'expert'; tab: string; height: number | null }

export function parsePanelConfig(raw: Record<string, unknown>): PanelConfig {
  const { tab = 'topology', height } = raw;
  if (typeof tab !== 'string' || !Object.keys(PANEL_TABS).includes(tab)) {
    throw new Error(`„tab“: ${String(tab)} gibt es nicht. Möglich: ${Object.keys(PANEL_TABS).join(', ')}`);
  }
  return {
    // A tab only exists in the expert view, so naming one is enough.
    view: raw.view === 'expert' || (raw.view === undefined && raw.tab !== undefined) ? 'expert' : 'simple',
    tab,
    height: typeof height === 'number' && height > 0 ? Math.min(8000, Math.max(300, height)) : null,
  };
}

/** What the panel element takes as `start`. */
export function panelStart(c: PanelConfig): { view: PanelConfig['view']; tab: string; module: string | null } {
  const [tab, module = null] = c.tab.split('/');
  return { view: c.view, tab, module };
}

/** The panel as Home Assistant registered it; null for a user who may not open it. */
export function panelModuleUrl(hass: unknown): string | null {
  const panels = (hass as { panels?: Record<string, { config?: { _panel_custom?: { module_url?: unknown } } } | undefined> } | null)?.panels;
  const url = panels?.['openwrt-topology']?.config?._panel_custom?.module_url;
  return typeof url === 'string' && url.startsWith('/openwrt_router_topology/') ? url : null;
}
