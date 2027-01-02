/**
 * main.tsx — Entry point for both dev mode and HA panel (webcomponent).
 *
 * Dev mode:  if <div id="root"> exists, mounts TopologyView with MOCK_DATA.
 * HA mode:   defines the custom element <openwrt-topology-panel-de> (English
 *            bundle: …-en) that receives the `hass` object from the loader
 *            (loader/panelLoader.ts), fetches live data, and renders TopologyView.
 */

import React from 'react';
import { createRoot } from 'react-dom/client';
import type { Root } from 'react-dom/client';
import topologyCSS from './topology.css?inline';
import simpleCSS from './simple/simple.css?inline';
import glossaryCSS from './glossary/glossary.css?inline';
import internetLogCSS from './internetlog/internetlog.css?inline';
import weeklyCSS from './weekly/weekly.css?inline';
import vpnCSS from './vpn/vpn.css?inline';
import openingsCSS from './openings/openings.css?inline';
import assistCSS from './portassist/assist.css?inline';
import dhcpCSS from './dhcp/dhcp.css?inline';
import firewallCSS from './firewall/firewall.css?inline';
import wifiPassCSS from './wifipass/wifipass.css?inline';
import replaceCSS from './replace/replace.css?inline';
import remoteCSS from './remote/remote.css?inline';
import firmwareCSS from './firmware/firmware.css?inline';
import usageCSS from './usage/usage.css?inline';
import healingCSS from './healing/healing.css?inline';
import tuneCSS from './wifitune/tune.css?inline';
import choiceCSS from './choice/choice.css?inline';
import troubleCSS from './trouble/trouble.css?inline';
import linksCSS from './links/links.css?inline';
import placementCSS from './placement/placement.css?inline';
import helpCSS from './helpcheck/help.css?inline';
import newcomersCSS from './newcomers/newcomers.css?inline';
import nightCSS from './nightrest/night.css?inline';
import sheetCSS from './emergency/sheet.css?inline';
import whatIfCSS from './whatif/whatif.css?inline';
import changesCSS from './changes/changes.css?inline';
import logCSS from './log/log.css?inline';
import vacationCSS from './vacation/vacation.css?inline';
import controlsCSS from './brand/controls.css?inline';
import recordsCSS from './records/records.css?inline';
import { brandCss, installBrandFonts, OWL_SCOPE_CLASS } from './brand/owlBrand';
import { PanelRoot } from './simple/PanelRoot';
import { createGuestApi, type GuestApi } from './simple/guestApi';
import { createPauseApi, type PauseApi } from './pause/pauseApi';
import { adaptSnapshot, createIntelApi, createInternetLogApi, fetchTopologyData, hassAccessToken, TopologyFetchError, type HassLike } from './api';
import type { TopologyData } from './types';
import { plainError, type PlainError } from './brand/plainError';
import { StaleNote, TechDetail } from './brand/Controls';
import { MOCK_DATA, mockPoll } from './mockData';
import type { SidebarTab } from './components/Sidebar';
import type { ViewMode } from './simple/viewMode';
import { openEnterpriseTab, registerEnterpriseTab } from './enterprise/registry';
import { bindConfigHass, installConfigMock } from './enterprise/config/register';
import { bindSecurityHass, installSecurityMock, securityCardApi } from './enterprise/security/register';
import { bindDiagnosticsHass, installDiagMock } from './enterprise/diagnostics/register';
import { bindWifiHass } from './enterprise/wifi/register';
import { bindTrafficHass, installUsage } from './enterprise/traffic/register';
import { bindTimeMachineHass, installLog } from './enterprise/timemachine/register';
import { bindSelfHealingHass, installHealApi, installSelfHealingMock } from './enterprise/selfhealing/register';
import backupsCSS from './backups/backups.css?inline';
import { createConfigApi } from './enterprise/config/configApi';
import type { ConfigApi } from './enterprise/config/configTypes';
import { installWeekly } from './weekly/register';
import { createWeeklyApi, type WeeklyApi } from './weekly/weeklyApi';
import { installVpn } from './vpn/register';
import { createVpnApi, type VpnApi } from './vpn/vpnApi';
import { installFirewall } from './firewall/register';
import { createFirewallApi, type FirewallApi } from './firewall/firewallApi';
import { installOpenings } from './openings/register';
import { createOpeningsApi, type OpeningsApi } from './openings/openingsApi';
import { installWifiPass } from './wifipass/register';
import { createWifiPassApi, type WifiPassApi } from './wifipass/wifiPassApi';
import { installDhcp } from './dhcp/register';
import { createDhcpApi, type DhcpApi } from './dhcp/dhcpApi';
import { installReplace } from './replace/register';
import { createReplaceApi, type ReplaceApi } from './replace/replaceApi';
import { installFirmware } from './firmware/register';
import { createFirmwareApi, type FirmwareApi } from './firmware/firmwareApi';
import { createUsageApi, type UsageApi } from './usage/usageApi';
import { createHealApi, type HealApi } from './healing/healApi';
import { installTune } from './wifitune/register';
import { createTuneApi } from './wifitune/tuneApi';
import { createRecordApi, type RecordApi } from './records/recordApi';
import { kindCategory } from './records/recordModel';
import type { TuneApi } from './wifitune/tuneModel';
import { createLayoutApi, type LayoutApi } from './routercard/layoutApi';
import { createLinksApi } from './links/linksApi';
import { createChoiceApi } from './choice/choiceApi';
import type { ChoiceApi } from './choice/choiceModel';
import type { TroubleApi } from './trouble/troubleModel';
import { createPlacementApi, type PlacementApi } from './placement/placementApi';
import { installPlacement } from './placement/register';
import type { LinksApi } from './links/linksModel';
import { createHelpApi } from './helpcheck/helpApi';
import type { HelpApi } from './helpcheck/helpModel';
import { installNight } from './nightrest/register';
import { installHaLink } from './utils/haLink';
import { createNightApi, type NightApi } from './nightrest/nightApi';
import { createSheetApi, type SheetApi } from './emergency/sheetApi';
import { installNewDevices } from './newcomers/register';
import { createNewApi, type NewApi } from './newcomers/newApi';
import { focusOf, type NewFocus } from './newcomers/newModel';
import { installWhatIf } from './whatif/register';
import { createWhatIfApi } from './whatif/whatifApi';
import type { WhatIfApi } from './whatif/whatifModel';
import { installChanges } from './changes/register';
import { createChangeApi, type ChangeApi } from './changes/changeApi';
import { createLogApi, type LogApi } from './log/logApi';
import { installVacation } from './vacation/register';
import { createVacationApi, type VacationApi } from './vacation/vacationApi';

// ── HA Webcomponent ──────────────────────────────────────────────────────

const REFRESH_MS = 30_000;

/** Brand tokens + theme layer, then the panel's own stylesheet (one <style>). */
const PANEL_CSS = `${brandCss()}\n${topologyCSS}\n${simpleCSS}\n${glossaryCSS}\n${internetLogCSS}\n${weeklyCSS}\n${usageCSS}\n${healingCSS}\n${tuneCSS}\n${recordsCSS}\n${vpnCSS}\n${openingsCSS}\n${assistCSS}\n${firewallCSS}\n${remoteCSS}\n${backupsCSS}\n${linksCSS}\n${choiceCSS}\n${troubleCSS}\n${placementCSS}\n${helpCSS}\n${nightCSS}\n${sheetCSS}\n${newcomersCSS}\n${whatIfCSS}\n${changesCSS}\n${logCSS}\n${vacationCSS}\n${firmwareCSS}\n${wifiPassCSS}\n${dhcpCSS}\n${replaceCSS}\n${controlsCSS}`;

/** Why requests are paused / refused: 401 waits for a new token, 403 for rights. */
type AuthBlock = 'expired' | 'forbidden' | null;

function httpStatus(err: unknown): number | null {
  if (err instanceof TopologyFetchError) return err.status;
  // Last resort for errors that only carry the status in their text.
  const m = /\bHTTP (\d{3})\b/.exec(String(err));
  return m ? Number(m[1]) : null;
}


class OpenWrtTopologyPanel extends HTMLElement {
  private _root: Root | null = null;
  private _hass: HassLike | null = null;
  // Network intelligence client (P7); reads the current hass on every call.
  private readonly _intel = createIntelApi(() => this._hass);
  private readonly _guest = createGuestApi(() => this._hass);
  private readonly _pause = createPauseApi(() => this._hass);
  private readonly _layout = createLayoutApi(() => this._hass);
  private readonly _internetLog = createInternetLogApi(() => this._hass);
  // Weekly report: card in "Einfach", Enterprise tab in "Experte".
  private readonly _weekly = createWeeklyApi(() => this._hass);
  // VPN and DDNS: cards in "Einfach", Enterprise tab in "Experte"; switching goes through the entities.
  private readonly _vpn = createVpnApi(() => this._hass);
  // Open ports: card in "Einfach", Enterprise tab in "Experte" (administrators only).
  private readonly _openings = createOpeningsApi(() => this._hass);
  private readonly _firewall = createFirewallApi(() => this._hass);
  // Router updates: card in "Einfach", Enterprise tab in "Experte"; administrators only.
  private readonly _firmware = createFirmwareApi(() => this._hass);
  // Wi-Fi password on all routers: card in "Einfach", Enterprise tab in "Experte"; administrators only.
  private readonly _wifiPass = createWifiPassApi(() => this._hass);
  // Addresses (DHCP) of all routers: card in "Einfach", Enterprise tab in "Experte"; administrators only.
  private readonly _dhcp = createDhcpApi(() => this._hass);
  private readonly _replace = createReplaceApi(() => this._hass);
  // Internet usage: card in "Einfach", top of Traffic Analytics in "Experte".
  private readonly _usage = createUsageApi(() => this._hass);
  // The one Self-Healing choice: card in "Einfach", section of the tab in "Experte".
  private readonly _heal = createHealApi(() => this._hass);
  // Fleet Wi-Fi tuning: card in "Einfach", Enterprise tab in "Experte".
  private readonly _tune = createTuneApi(() => this._hass);
  // Devices on their best router: card in "Einfach", section of the tuning tab in "Experte".
  private readonly _choice = createChoiceApi(() => this._hass);
  // Router backups: card in "Einfach" (administrators), Enterprise tab in "Experte".
  private readonly _backups = createConfigApi(() => this._hass);
  // Router tests: card in "Einfach"; the numbers are in the Network Diagnostics tab.
  private readonly _links = createLinksApi(() => this._hass);
  private readonly _placement = createPlacementApi(() => this._hass);
  // "Mein Internet geht nicht": the button in "Einfach"; asks only when pressed.
  private readonly _help = createHelpApi(() => this._hass);
  // Wi-Fi night rest: card in "Einfach", Enterprise tab in "Experte".
  private readonly _night = createNightApi(() => this._hass);
  // Printed emergency sheet: card in "Einfach".
  private readonly _sheet = createSheetApi(() => this._hass);
  // New devices: card in "Einfach", Enterprise tab in "Experte" (administrators only).
  private readonly _newDevices = createNewApi(() => this._hass);
  /** The device of a message tapped on the phone (?new=…). */
  private _newFocus: NewFocus | null = null;
  private readonly _onLocation = () => {
    if (this._takeFocus() && this._lastData) this._renderTopology(this._lastData, null);
  };
  // What stops working without a router: rows in "Einfach", tab and detail panel in "Experte".
  private readonly _whatIf = createWhatIfApi(() => this._hass);
  // Changes on the network, each with its way back; administrators only.
  private readonly _changes = createChangeApi(() => this._hass);
  private readonly _log = createLogApi(() => this._hass);
  // Holiday mode: likewise.
  private readonly _vacation = createVacationApi(() => this._hass);
  // Names and notes of the devices; a saved one shows without waiting for the poll.
  private readonly _records = createRecordApi(() => this._hass, () => this._reload());
  private _refreshTimer: ReturnType<typeof setInterval> | null = null;
  private _retryTimer: ReturnType<typeof setTimeout> | null = null;
  private _fetching = false;
  /** Something was saved while a request was running: ask once more. */
  private _again = false;
  /** Set by the dashboard card before it adds the element: view, tab and Enterprise module to start with. */
  start: { view: ViewMode; tab: SidebarTab; module: string | null } | null = null;
  // Last successfully loaded topology — kept on screen across transient errors.
  private _lastData: TopologyData | null = null;
  private _authBlock: AuthBlock = null;
  // Token that got the 401: requests resume only once HA hands us another one.
  private _blockedToken: string | undefined = undefined;
  private readonly _onVisibility = () => {
    // callApi path (no token to compare): one attempt each time the tab
    // becomes visible again — event-driven, so no request loop.
    if (document.visibilityState === 'visible' && this._authBlock === 'expired') {
      this._resume();
    }
  };

  constructor() {
    super();
    // Configuration Manager tab (Enterprise): the same client as the card in "Einfach".
    bindConfigHass(() => this._hass, this._backups);
    // Security Center tab (Enterprise): same hass, read-only observation.
    bindSecurityHass(() => this._hass);
    // Network Diagnostics tab (Enterprise): same hass; run and settings for admins only.
    bindDiagnosticsHass(() => this._hass);
    // WiFi Intelligence tab (Enterprise): same hass; observes and recommends only.
    bindWifiHass(() => this._hass);
    // Traffic Analytics tab (Enterprise): same hass; reads only, flows for admins.
    bindTrafficHass(() => this._hass);
    // Network Time Machine tab (Enterprise): same hass; reads only.
    bindTimeMachineHass(() => this._hass);
    installLog(this._log);
    // Self-Healing Center tab (Enterprise): same hass; reads only (observe only in 1.53.0).
    bindSelfHealingHass(() => this._hass);
    installHealApi(this._heal);
    installWeekly(this._weekly);
    installVpn(this._vpn);
    installOpenings(this._openings);
    installFirewall(this._firewall);
    installFirmware(this._firmware);
    installWifiPass(this._wifiPass);
    installDhcp(this._dhcp);
    installReplace(this._replace);
    installUsage(this._usage);
    installTune(this._tune, this._choice);
    installNight(this._night);
    installChanges(this._changes, () => this._hass?.user?.is_admin === true);
    installVacation(this._vacation);
    installHaLink(() => this._hass, this);
    installWhatIf(this._whatIf);
  }

  connectedCallback() {
    this.style.display = 'block';
    this.style.height = '100%';
    // Anchor for the error note that can be closed.
    this.style.position = 'relative';
    // IoT OWL brand: tokens live on this element; fonts go into document.head
    // (Chrome ignores @font-face inside a shadow root).
    this.classList.add(OWL_SCOPE_CLASS);
    installBrandFonts();

    // Inject CSS as a sibling <style> element — NOT inside the React container.
    // React's createRoot().render() would otherwise remove it when it replaces
    // the container's children on first render.
    const styleEl = document.createElement('style');
    styleEl.textContent = PANEL_CSS;
    this.appendChild(styleEl);

    // Mount React into a separate <div> so React DOM updates never touch the
    // <style> element injected above.
    const reactContainer = document.createElement('div');
    reactContainer.style.cssText = 'height:100%;display:contents';
    this.appendChild(reactContainer);

    this._root = createRoot(reactContainer);
    document.addEventListener('visibilitychange', this._onVisibility);
    // The app opens a tapped message in a panel that is already there.
    window.addEventListener('location-changed', this._onLocation);
    this._takeFocus();

    // Re-attached while the session is expired: show that, request nothing
    // until the token changes or the tab becomes visible again.
    if (this._authBlock === 'expired') {
      this._renderExpired();
      return;
    }
    this._renderMessage('Dein Netzwerk wird geladen …', null);

    // Wait 500 ms for HA navigation transition to complete before first fetch.
    // HA's callApi uses the navigation AbortSignal — fetching immediately
    // causes an AbortError while the panel transition is still in progress.
    this._retryTimer = setTimeout(() => void this._fetchAndRender(), 500);
    this._startPolling();
  }

  disconnectedCallback() {
    document.removeEventListener('visibilitychange', this._onVisibility);
    window.removeEventListener('location-changed', this._onLocation);
    this._stopPolling();
    if (this._retryTimer) clearTimeout(this._retryTimer);
    this._retryTimer = null;
    this._root?.unmount();
    this._root = null;
  }

  // HA calls this setter on every state update — just store the reference.
  // After a 401, requests resume only when the access token actually changed
  // (HA refreshed it); retrying with the same token would loop on 401.
  set hass(hass: HassLike) {
    this._hass = hass;
    if (this._authBlock !== 'expired' || !hass) return;
    const token = hassAccessToken(hass);
    if (token === undefined || token === this._blockedToken) return;
    this._resume();
  }

  /** Leave the 401 block with ONE request; polling restarts only on success. */
  private _resume() {
    if (!this._root) return;
    this._authBlock = null;
    this._blockedToken = undefined;
    void this._fetchAndRender();
  }

  private _startPolling() {
    if (this._refreshTimer) return;
    this._refreshTimer = setInterval(() => void this._fetchAndRender(), REFRESH_MS);
  }

  private _stopPolling() {
    if (this._refreshTimer) clearInterval(this._refreshTimer);
    this._refreshTimer = null;
  }

  private _reload() {
    if (this._fetching) this._again = true;
    else void this._fetchAndRender();
  }

  private async _fetchAndRender() {
    if (!this._hass || !this._root || this._fetching || this._authBlock === 'expired') return;
    this._fetching = true;
    const hass = this._hass;
    try {
      const topologyData = await fetchTopologyData(hass);
      if (!this._root) return;
      this._authBlock = null;
      this._lastData = topologyData;
      this._renderTopology(topologyData, null);
      this._startPolling();
    } catch (err) {
      // AbortError = HA navigation still in progress — retry after 1 s
      if ((err as Error)?.name === 'AbortError') {
        this._retryTimer = setTimeout(() => void this._fetchAndRender(), 1_000);
        return;
      }
      if (!this._root) return;

      const status = httpStatus(err);

      // 401 even after fetchTopologyData's one refresh-and-retry: stop
      // requesting until the token changes (or the tab becomes visible).
      if (status === 401) {
        this._authBlock = 'expired';
        this._blockedToken = hassAccessToken(hass);
        this._stopPolling();
        this._renderExpired();
        return;
      }

      // 403 = not an admin and the panel is not opened to all users. Drop
      // the cached view (no longer allowed). Polling continues at the normal
      // interval (one request per 30 s), so the view comes back by itself
      // once an admin enables the option.
      if (status === 403) {
        this._authBlock = 'forbidden';
        this._lastData = null;
        this._startPolling();
        this._root.render(
          <div className="owl-msg owl-msg--warn">
            <strong>Nur für Administratoren.</strong>{' '}
            Die Netzwerk-Topologie ist auf Administratoren beschränkt. Ein Administrator
            kann sie in den Optionen der OpenWrt-Router-Integration
            („Panel für alle Benutzer öffnen“) für alle Benutzer freigeben.
          </div>,
        );
        return;
      }

      // Not an auth problem: keep the normal 30 s polling (also after a
      // resume from the 401 block) so the view recovers by itself.
      this._startPolling();

      // Transient error (500, network, 410 during a reload …): keep the last
      // good topology and flag the problem instead of blanking the view.
      if (this._lastData) {
        this._renderTopology(this._lastData, plainError(err));
        return;
      }

      this._renderMessage(plainError(err), 'err');
    } finally {
      this._fetching = false;
      if (this._again) {
        this._again = false;
        void this._fetchAndRender();
      }
    }
  }

  /** Reads ?new=… once and takes it out of the address, so a reload does not ask again. */
  private _takeFocus(): boolean {
    const focus = location.pathname?.startsWith('/openwrt-topology') ? focusOf(location.search) : null;
    if (!focus) return false;
    this._newFocus = focus;
    history.replaceState(history.state, '', location.pathname + location.hash);
    return true;
  }

  private _renderTopology(data: TopologyData, staleError: PlainError | null) {
    if (this.start?.module) {
      openEnterpriseTab({ tab: this.start.module, objectType: null, objectId: null, versionId: null, routerId: null, fresh: true });
      this.start = { ...this.start, module: null };
    }
    const admin = this._hass?.user?.is_admin === true;
    installNewDevices(admin ? this._newDevices : null, this._guest);
    installPlacement(this._hass?.user?.is_admin === true ? this._placement : null);
    this._root?.render(
      <React.StrictMode>
        <PanelRoot data={data} intel={this._intel} guest={this._guest} pause={this._pause} layout={this._layout} internetLog={this._internetLog} weekly={this._weekly} openings={this._openings} firewall={this._firewall} security={securityCardApi} vpn={this._vpn} wifiPass={this._wifiPass} dhcp={this._dhcp} replace={this._replace} firmware={this._firmware} usage={this._usage} heal={this._heal} tune={this._tune} records={this._records} backups={this._hass?.user?.is_admin === true ? this._backups : undefined} links={this._links} choice={this._choice} trouble={this._intel} placement={this._hass?.user?.is_admin === true ? this._placement : undefined} help={this._help} night={this._night} sheet={this._sheet} newDevices={admin ? this._newDevices : undefined} newFocus={this._newFocus} whatIf={this._whatIf} changes={admin ? this._changes : undefined} log={admin ? this._log : undefined} vacation={this._vacation} isAdmin={this._hass?.user?.is_admin === true} start={this.start} language={this._hass?.language} />
        {staleError && <StaleNote error={staleError} />}
      </React.StrictMode>,
    );
  }

  private _renderExpired() {
    this._root?.render(
      <div className="owl-msg owl-msg--warn">
        <strong>Sitzung abgelaufen.</strong>{' '}
        <a href="#" onClick={e => { e.preventDefault(); window.location.reload(); }}>
          Seite neu laden
        </a>
      </div>,
    );
  }

  private _renderMessage(message: string | PlainError, tone: 'err' | null) {
    const plain = typeof message === 'string' ? null : message;
    this._root?.render(
      <div className={tone ? `owl-msg owl-msg--${tone}` : 'owl-msg'} role={tone ? 'alert' : 'status'}>
        {plain ? <>Dein Netzwerk lässt sich gerade nicht laden. {plain.text} Der nächste Versuch läuft von selbst.<TechDetail detail={plain.detail} /></> : (message as string)}
      </div>,
    );
  }
}

// The English bundle says "…-en" here (i18n/en/_overrides.json). Home Assistant's
// <openwrt-topology-panel> is loader/panelLoader.ts, which picks one of the two.
const ELEMENT = 'openwrt-topology-panel-de';
if (!customElements.get(ELEMENT)) customElements.define(ELEMENT, OpenWrtTopologyPanel);

// ── Dev mode mount ────────────────────────────────────────────────────────

const rootEl = document.getElementById('root');
if (rootEl) {
  // Mount inside a shadow root like HA does, so CSS that only works in a
  // plain document (e.g. variables on :root) fails here too instead of
  // only in Home Assistant. The stylesheet is bundled as an inline string.
  const shadow = rootEl.attachShadow({ mode: 'open' });
  const devStyle = document.createElement('style');
  devStyle.textContent = PANEL_CSS;
  installBrandFonts();
  shadow.appendChild(devStyle);
  const devContainer = document.createElement('div');
  devContainer.style.cssText = 'height:100%;display:contents';
  devContainer.className = OWL_SCOPE_CLASS;
  shadow.appendChild(devContainer);
  // DEV/MOCK ONLY — placeholder module so the Enterprise sub-tab bar can be
  // seen; never registered in the HA panel build path.
  // ?nomock starts the page without it (production-like: no Enterprise entry).
  if (!new URLSearchParams(location.search).has('nomock')) registerEnterpriseTab({
    id: 'dev-mock', title: 'Mock-Modul (nur Dev)', order: 999,
    component: () => <div className="view-empty">Mock-Inhalt — nur im Dev-Modus.</div>,
  });
  // DEV ONLY — ?configmock[=scenario] runs the Configuration Manager tab on
  // the in-memory mock backend. The import sits behind import.meta.env.DEV,
  // so the production build drops it (and the mock) completely.
  const devParams = new URLSearchParams(location.search);
  // DEV ONLY — ?safearea=<top>,<bottom> (px, e.g. 59,34 for an iPhone Pro
  // Max) mimics Home Assistant >= 2026.8: the --safe-area-inset-* variables
  // and the custom-panel container (here #root) padded by them, box-sizing
  // border-box, one viewport tall and clipping. <html>/<body> stay untouched.
  if (import.meta.env.DEV && devParams.has('safearea')) {
    const [top = 0, bottom = 0] = (devParams.get('safearea') || '').split(',').map(v => Number(v) || 0);
    rootEl.style.cssText = `--safe-area-inset-top:${top}px;--safe-area-inset-bottom:${bottom}px;`
      + 'display:block;box-sizing:border-box;height:100vh;height:100dvh;overflow:hidden;'
      + 'padding-top:var(--safe-area-inset-top);padding-bottom:var(--safe-area-inset-bottom)';
  }
  // DEV ONLY — ?securitymock[=scenario] runs the Security Center tab on the
  // in-memory mock backend (invented data); dropped from the production build.
  if (import.meta.env.DEV && devParams.has('securitymock')) {
    void import('./enterprise/security/securityMock').then(m => {
      const scenario = devParams.get('securitymock') || 'default';
      installSecurityMock(() => m.mockHass(scenario), m.createMockSecurityApi(scenario));
      devSecurity = securityCardApi;
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?selfhealingmock[=scenario] runs the Self-Healing tab on
  // recorded route answers (shFixture.json; =released: shFixtureReleased.json
  // with the delivery latch open); dropped from the production build.
  if (import.meta.env.DEV && devParams.has('selfhealingmock')) {
    void import('./enterprise/selfhealing/shMock').then(m => {
      const scenario = devParams.get('selfhealingmock') || 'default';
      const hass = m.mockHass(scenario, devParams.get('shlang'));
      installSelfHealingMock(() => hass, m.createMockShApi(scenario), m.createMockShWriteApi(scenario));
    });
  }
  // DEV ONLY — ?diagnosemock shows the Diagnose tab (ten tabs with the mock
  // Enterprise tab, as in a real instance with network intelligence). There
  // is no backend: the tab itself shows its load error.
  const devIntel = import.meta.env.DEV && devParams.has('diagnosemock') ? createIntelApi(() => null) : undefined;
  // DEV ONLY — an invented internet log.
  const devLog = import.meta.env.DEV ? (days: number) => import('./internetlog/ilMock').then(m => m.mockInternetLog(days)) : undefined;
  // ?lang=en shows the explanations of technical terms in English; the other
  // texts come in English from `npm run dev:en` (docs/panel-language.md).
  // ?nonadmin starts like a user without admin rights (view "Einfach").
  const devRoot = createRoot(devContainer);
  let devGuest: GuestApi | undefined;
  let devPause: PauseApi | undefined;
  let devLayout: LayoutApi | undefined;
  let devWeekly: WeeklyApi | undefined;
  let devVpn: VpnApi | undefined;
  let devOpenings: OpeningsApi | undefined;
  let devFirewall: FirewallApi | undefined;
  let devSecurity: typeof securityCardApi | undefined;
  let devWifiPass: WifiPassApi | undefined;
  let devDhcp: DhcpApi | undefined;
  let devReplace: ReplaceApi | undefined;
  let devFirmware: FirmwareApi | undefined;
  let devUsage: UsageApi | undefined;
  let devHeal: HealApi | undefined;
  let devTune: TuneApi | undefined;
  let devBackups: ConfigApi | undefined;
  let devLinks: LinksApi | undefined;
  let devChoice: ChoiceApi | undefined;
  let devTrouble: TroubleApi | undefined;
  let devPlacement: PlacementApi | undefined;
  let devHelp: HelpApi | undefined;
  let devNight: NightApi | undefined;
  let devSheet: SheetApi | undefined;
  let devNew: NewApi | undefined;
  let devWhatIf: WhatIfApi | undefined;
  let devChanges: ChangeApi | undefined;
  let devLogApi: LogApi | undefined;
  let devVacation: VacationApi | undefined;
  let devRecords: RecordApi | undefined;
  const devFocus = focusOf(location.search);
  const renderDev = (data: TopologyData) => devRoot.render(
    <React.StrictMode>
      <PanelRoot data={data} intel={devIntel} guest={devGuest} pause={devPause} layout={devLayout} internetLog={devLog} weekly={devWeekly} openings={devOpenings} firewall={devFirewall} security={devSecurity} vpn={devVpn} wifiPass={devWifiPass} dhcp={devDhcp} replace={devReplace} firmware={devFirmware} usage={devUsage} heal={devHeal} tune={devTune} records={devRecords} backups={devBackups} links={devLinks} choice={devChoice} trouble={devTrouble} placement={devPlacement} help={devHelp} night={devNight} sheet={devSheet} newDevices={devNew} newFocus={devFocus} whatIf={devWhatIf} changes={devChanges} log={devLogApi} vacation={devVacation} isAdmin={!devParams.has('nonadmin')} language={devParams.get('lang') ?? undefined} />
    </React.StrictMode>,
  );
  renderDev(MOCK_DATA);
  if (import.meta.env.DEV && devParams.has('configmock')) {
    void import('./enterprise/config/configMock').then(m => {
      const api = m.createMockConfigApi(devParams.get('configmock') || 'default');
      installConfigMock(() => m.MOCK_HASS, api);
      if (!devParams.has('nonadmin')) devBackups = api;
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — invented guest networks; dropped from the production build.
  if (import.meta.env.DEV) {
    void import('./simple/guestMock').then(m => {
      devGuest = m.createMockGuestApi(!devParams.has('nonadmin'));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — device records in memory; a saved name shows at once.
  if (import.meta.env.DEV) {
    void import('./records/recordMock').then(({ createMockRecordApi }) => {
      const named = (): TopologyData => ({
        ...MOCK_DATA,
        clients: MOCK_DATA.clients.map(c => {
          const record = mock.records.get(c.mac.toLowerCase());
          return record ? { ...c, name: record.name ?? c.name, record, category: kindCategory(record.kind) ?? c.category } : c;
        }),
      });
      const mock = createMockRecordApi(!devParams.has('nonadmin'), MOCK_DATA, () => renderDev(named()));
      devRecords = mock;
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — an invented fleet for the Wi-Fi tuning (?tune=auto|admin|tuned|unknown|scan).
  if (import.meta.env.DEV) {
    void import('./wifitune/tuneMock').then(m => {
      devTune = m.createMockTuneApi(!devParams.has('nonadmin'), devParams.get('tune') ?? 'auto');
      installTune(devTune);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?whatifmock[=gaps|single] shows what stops working without a router.
  if (import.meta.env.DEV && devParams.has('whatifmock')) {
    void import('./whatif/whatifMock').then(m => {
      devWhatIf = m.createMockWhatIfApi(devParams.get('whatifmock') || 'default');
      installWhatIf(devWhatIf);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?choicemock[=hints|ok|single|unknown] shows devices on the wrong router.
  if (import.meta.env.DEV && devParams.has('choicemock')) {
    void Promise.all([import('./choice/choiceMock'), import('./wifitune/tuneMock')]).then(([m, t]) => {
      devChoice = m.createMockChoiceApi(devParams.get('choicemock') || 'hints');
      devTune = t.createMockTuneApi(!devParams.has('nonadmin'), devParams.get('tune') ?? 'auto');
      installTune(devTune, devChoice);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?troublemock[=hints|ok|learning|empty] shows devices that keep dropping out.
  if (import.meta.env.DEV && devParams.has('troublemock')) {
    void import('./trouble/troubleMock').then(m => {
      devTrouble = m.createMockTroubleApi(devParams.get('troublemock') || 'hints');
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?diagmock runs the Network Diagnostics tab on invented data.
  if (import.meta.env.DEV && devParams.has('diagmock')) {
    void import('./enterprise/diagnostics/diagMock').then(m => {
      const admin = !devParams.has('nonadmin');
      installDiagMock(() => ({ callApi: () => Promise.reject(new Error('mock')), user: { is_admin: admin } }), m.createMockDiagApi(admin));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?linksmock[=off|good|stuck|waiting] shows the router tests with invented routers.
  if (import.meta.env.DEV && devParams.has('linksmock')) {
    void import('./links/linksMock').then(m => {
      devLinks = m.createMockLinksApi(devParams.get('linksmock') || 'stuck', !devParams.has('nonadmin'));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?placementmock[=empty|good] walks through an invented home.
  if (import.meta.env.DEV && devParams.has('placementmock') && !devParams.has('nonadmin')) {
    void import('./placement/placementMock').then(m => {
      devPlacement = m.createMockPlacementApi(devParams.get('placementmock') || 'default');
      installPlacement(devPlacement);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?helpmock[=provider|main_down|router_down|weak|device|offline] plays the internet help.
  if (import.meta.env.DEV) {
    void import('./helpcheck/helpMock').then(m => {
      devHelp = m.createMockHelpApi(devParams.get('helpmock') || 'ok');
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?sheetmock[=filled|empty|nomodem] shows the emergency sheet.
  if (import.meta.env.DEV && devParams.has('sheetmock')) {
    void import('./emergency/sheetMock').then(m => {
      devSheet = m.createMockSheetApi(devParams.get('sheetmock') || 'filled', !devParams.has('nonadmin'));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?changesmock[=empty|inuse] shows the list of changes.
  if (import.meta.env.DEV && devParams.has('changesmock') && !devParams.has('nonadmin')) {
    void import('./changes/changeMock').then(m => {
      devChanges = m.createMockChangeApi(devParams.get('changesmock') || 'default');
      installChanges(devChanges, () => true);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?logmock[=off|empty|fail|…] shows the log ("Protokoll", "Was ist passiert?").
  if (import.meta.env.DEV && devParams.has('logmock')) {
    void import('./log/logMock').then(m => {
      const admin = !devParams.has('nonadmin');
      const api = m.createMockLogApi(devParams.get('logmock') || 'default');
      bindTimeMachineHass(() => ({ callApi: () => Promise.reject(new Error('mock')), user: { is_admin: admin } }));
      installLog(api);
      devLogApi = admin ? api : undefined;
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?vacationmock[=new|ready|on|back|late] shows the holiday mode.
  if (import.meta.env.DEV && devParams.has('vacationmock')) {
    void import('./vacation/vacationMock').then(m => {
      devVacation = m.createMockVacationApi(devParams.get('vacationmock') || 'new', !devParams.has('nonadmin'));
      installVacation(devVacation);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?nightmock[=off|waiting|resting|skipped|late] shows the Wi-Fi night rest.
  if (import.meta.env.DEV && devParams.has('nightmock')) {
    void import('./nightrest/nightMock').then(m => {
      devNight = m.createMockNightApi(devParams.get('nightmock') || 'off', !devParams.has('nonadmin'));
      installNight(devNight);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?newmock[=off|default|block|quiet|outside] shows new devices (&new=d1&do=block: a tapped message).
  if (import.meta.env.DEV && devParams.has('newmock') && !devParams.has('nonadmin')) {
    void import('./newcomers/newMock').then(m => {
      devNew = m.createMockNewApi(devParams.get('newmock') || 'default');
      installNewDevices(devNew, devGuest);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?pausemock shows the internet pause (&pausesetup: not set up yet).
  if (import.meta.env.DEV && devParams.has('pausemock')) {
    void import('./pause/pauseMock').then(m => {
      devPause = m.createMockPauseApi(!devParams.has('nonadmin'));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?layoutmock saves the router positions for everyone (until a reload).
  if (import.meta.env.DEV && devParams.has('layoutmock')) {
    void import('./routercard/layoutMock').then(m => {
      devLayout = m.mockLayoutApi(!devParams.has('nonadmin'));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?weeklymock shows the weekly report with invented weeks.
  if (import.meta.env.DEV && devParams.has('weeklymock')) {
    void import('./weekly/weeklyMock').then(m => {
      devWeekly = m.createMockWeeklyApi(!devParams.has('nonadmin'));
      installWeekly(devWeekly);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?usagemock[=scenario] shows the internet usage with invented data
  // (usual, more, upload, off, learning, unknown), also in the Traffic Analytics tab.
  if (import.meta.env.DEV && devParams.has('usagemock')) {
    void import('./usage/usageMock').then(m => {
      devUsage = m.createMockUsageApi(!devParams.has('nonadmin'), devParams.get('usagemock') || 'usual');
      installUsage(devUsage);
      bindTrafficHass(() => ({
        user: { is_admin: !devParams.has('nonadmin') },
        callApi: () => Promise.reject({ status_code: 503 }),
      }));
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?healmock[=scenario] shows the Self-Healing choice with invented
  // answers (locked, ask, open, auto, manual; healing/healMock.ts).
  if (import.meta.env.DEV && devParams.has('healmock')) {
    void import('./healing/healMock').then(m => {
      devHeal = m.createMockHealApi(devParams.get('healmock') || 'locked', !devParams.has('nonadmin'));
      installHealApi(devHeal);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?vpnmock[=scenario] shows the VPN status with invented answers
  // (usual, idle, down, off, ddns, ddnsproblem, two, missing, denied, unreachable, none; vpn/vpnMock.ts).
  if (import.meta.env.DEV && devParams.has('vpnmock')) {
    void import('./vpn/vpnMock').then(m => {
      devVpn = m.createMockVpnApi(devParams.get('vpnmock') || 'usual', !devParams.has('nonadmin'));
      installVpn(devVpn);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?firewallmock[=safe|unreachable|off|trial|done|reverted] shows the firewall of an invented home.
  if (import.meta.env.DEV && devParams.has('firewallmock')) {
    void import('./firewall/firewallMock').then(m => {
      devFirewall = m.createMockFirewallApi(devParams.get('firewallmock') || 'open', !devParams.has('nonadmin'));
      installFirewall(devFirewall);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?openingsmock[=none|low|unreadable|nogateway] shows invented open ports;
  // =edit (also edit-ask, edit-taken, edit-cgnat, edit-cloud, edit-silent, edit-fixed, edit-changes) with the assistant.
  if (import.meta.env.DEV && devParams.has('openingsmock')) {
    void import('./openings/openingsMock').then(m => {
      devOpenings = m.createMockOpeningsApi(devParams.get('openingsmock') || 'default', !devParams.has('nonadmin'));
      installOpenings(devOpenings);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?replacemock[=locked|fail|unclear|ap|none] replaces an invented router.
  if (import.meta.env.DEV && devParams.has('replacemock')) {
    void import('./replace/replaceMock').then(m => {
      devReplace = m.createMockReplaceApi(devParams.get('replacemock') || 'default', 1500, !devParams.has('nonadmin'));
      installReplace(devReplace);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?wifipassmock[=locked|silent|fail|mixed] plays a password change on invented routers.
  if (import.meta.env.DEV && devParams.has('wifipassmock')) {
    void import('./wifipass/wifiPassMock').then(m => {
      devWifiPass = m.createMockWifiPassApi(devParams.get('wifipassmock') || 'default', 1500, !devParams.has('nonadmin'));
      installWifiPass(devWifiPass);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?dhcpmock[=locked|off|two|full|fail] plays DHCP changes on invented routers.
  if (import.meta.env.DEV && devParams.has('dhcpmock')) {
    void import('./dhcp/dhcpMock').then(m => {
      devDhcp = m.createMockDhcpApi(devParams.get('dhcpmock') || 'default', 900, !devParams.has('nonadmin'));
      installDhcp(devDhcp);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — ?firmwaremock[=locked|fail] plays router updates on invented routers.
  if (import.meta.env.DEV && devParams.has('firmwaremock')) {
    void import('./firmware/firmwareMock').then(m => {
      devFirmware = m.createMockFirmwareApi(devParams.get('firmwaremock') || 'default', 1500, !devParams.has('nonadmin'));
      installFirmware(devFirmware);
      renderDev(MOCK_DATA);
    });
  }
  // DEV ONLY — a "poll" every 10 s moves the mock's byte counters on wan,
  // lan1 and lan2 (lan3 stays put), so the activity LEDs can be watched.
  if (import.meta.env.DEV && !devParams.has('switchmock')) {
    let poll = 0;
    setInterval(() => renderDev(mockPoll(++poll)), 10_000);
  }
  // DEV ONLY — ?switchmock=<scenario> shows a real mesh snapshot with a managed
  // switch (switch/switchFixture.json: anchored, conflict, unreachable,
  // unanchored, configured_gateway, inferred_only, and since 1.57.0 the MAC
  // table cases fdb_direct, fdb_uplink_only, fdb_conflict); dropped from the build.
  if (import.meta.env.DEV && devParams.has('switchmock')) {
    void import('./switch/switchFixture.json').then(m => {
      const fixture = m.default as unknown as Record<string, Parameters<typeof adaptSnapshot>[0]>;
      const snap = fixture[devParams.get('switchmock') || 'conflict'] ?? fixture.conflict;
      renderDev(adaptSnapshot(snap));
    });
  }
}
