// Aus dem Projektstamm mit Node 24, Playwright und Chromium ausführen.
// Alle URLs werden im Test abgefangen. Keine Verbindung zu einem echten System.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve('custom_components/openwrt_router/frontend');
const snapshot = JSON.parse(fs.readFileSync(path.join(root, 'topology/src/utils/gatewaySnapshot.json')));
function devices(hostname) {
  return { can_edit: true, total: 1, devices: [{
    mac: '02:00:00:00:00:21', ha_name: null, hostname, ip: '192.0.2.21',
    manufacturer: null, vendor: null, random_mac: false, link: 'cable', router: null, record: null
  }] };
}
async function run(browser, lang, width) {
  const page = await browser.newPage({ viewport: { width, height: 844 }, locale: lang });
  const errors = [], bundles = [];
  let reads = 0, polls = 0, actions = 0, first;
  page.setDefaultTimeout(20000);
  page.on('pageerror', err => errors.push(err.message));
  await page.clock.install();
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.origin !== 'https://panel.test') {
      errors.push('Fremdanfrage');
      return route.abort();
    }
    const p = url.pathname;
    if (p === '/') return route.fulfill({ contentType: 'text/html', body:
      '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="margin:0;height:100vh"></body>' });
    if (/^\/(topology-panel|topology-bundle|router-cards-loader|router-cards)(\.en)?\.js$/.test(p)) {
      bundles.push(p + url.search);
      return route.fulfill({ contentType: 'text/javascript', path: path.join(root, 'dist', path.basename(p)) });
    }
    if (p === '/api/openwrt_topology/snapshot') {
      polls++;
      return route.fulfill({ json: { ...snapshot, generated_at: new Date(1767200000000 + polls * 30000).toISOString() } });
    }
    if (p === '/api/openwrt_router/devices') {
      reads++;
      if (reads === 1) { first = route; return; }
      return route.fulfill({ json: devices('Neuer-Stand') });
    }
    if (p === '/api/openwrt_router/devices/wake') {
      actions++;
      return route.fulfill({ status: 504, json: {} });
    }
    return route.fulfill({ status: 404, json: {} });
  });
  try {
    await page.goto('https://panel.test/');
    await page.evaluate(async lang => {
      localStorage.setItem('openwrt-topology-view', 'simple');
      customElements.define('home-assistant', class extends HTMLElement {});
      const ha = document.createElement('home-assistant');
      ha.hass = { language: lang, user: {is_admin: true},
        auth: {data: {access_token: 'example'}, refreshAccessToken: async () => {}},
        callWS: async () => ({value: {language: lang}}),
        callApi: async () => { throw {status_code: 404}; }
      };
      document.body.append(ha);
      await import('/router-cards-loader.js?v=probe');
      await import('/topology-panel.js?v=probe');
      const el = document.createElement('openwrt-topology-panel');
      el.hass = ha.hass;
      document.body.append(el);
    }, lang);
    await page.locator('.simple-tile').first().waitFor();
    await page.waitForFunction(() => window.customCards?.length === 4);
    const suffix = lang === 'en' ? '.en' : '';
    for (const name of ['topology-bundle', 'router-cards']) {
      assert(bundles.includes('/' + name + suffix + '.js?v=probe'));
    }
    const view = await page.locator('.simple-main').first().evaluate(el => ({
      width: el.clientWidth, overflow: el.scrollWidth - el.clientWidth
    }));
    console.log(lang, width, 'Panel, vier Karten registriert, Sprachdateien und v-Parameter geprüft', view);
    if (lang === 'de' && width === 360) {
      await page.getByRole('button', {name: /Kabelgeräte und ausgeschaltete Geräte/}).click();
      await page.getByText('Einen Moment …').first().waitFor();
      for (let i=0; i<100 && !first; i++) await new Promise(resolve => setTimeout(resolve, 50));
      assert(first);
      await page.clock.runFor(32000);
      for (let i=0; i<60 && reads < 2; i++) await new Promise(resolve => setTimeout(resolve, 50));
      console.log('Geräteliste bei noch offener erster Antwort', {polls, reads});
      if (reads > 1) await page.getByText('Neuer-Stand').first().waitFor();
      await first.fulfill({json: devices('Alter-Stand')}).catch(()=>{});
      await page.clock.runFor(400);
      await page.locator('.simple-device__name').first().waitFor();
      await new Promise(resolve => setTimeout(resolve, 600));
      const old = await page.getByText('Alter-Stand').count();
      const fresh = await page.getByText('Neuer-Stand').count();
      console.log('Nach verspäteter Antwort', {old, fresh});
      if (reads > 1 && old) errors.push('Ältere Antwort verdrängt neuere Daten');
      await page.getByText(old ? 'Alter-Stand' : 'Neuer-Stand').first().click();
      await page.getByRole('button', {name: 'Aufwecken'}).first().click();
      const wake = page.locator('.record-wake').filter({ has: page.getByRole('button', {name:'Aufwecken'}) }).first();
      await wake.waitFor();
      await wake.getByRole('button', {name:'Aufwecken'}).waitFor();
      for (let i=0; i<80 && !actions; i++) await new Promise(resolve => setTimeout(resolve, 50));
      await new Promise(resolve => setTimeout(resolve, 500));
      const hints = await wake.getByText(/Das Wecksignal ließ sich nicht senden|Versuche es in einer Minute/).allTextContents();
      const retry = await wake.getByRole('button', {name:'Erneut versuchen'}).count();
      console.log('HTTP 504 nach simuliertem Auftrag', {actions, hints, retry});
      assert.equal(actions, 1);
      if (hints.length || retry) errors.push('Auftrag nach 504 als gescheitert dargestellt oder erneuter Versuch angeboten');
    }
    if (view.overflow > 1) errors.push('Horizontales Überlaufen');
    if (errors.length) {console.log('Befunde', errors); process.exitCode = 1;}
  } finally {await page.close();}
}
(async () => {
  const browser = await chromium.launch();
  try {
    for (const lang of ['de','en']) for (const width of [1280,360]) {
      try { await run(browser, lang, width); } catch (e) { console.error(e); process.exitCode = 2; }
    }
  } finally { await browser.close(); }
})();
