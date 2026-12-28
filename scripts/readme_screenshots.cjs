// Example screenshots for README.md and docs/, taken from the panel in dev mode.
//
//   cd custom_components/openwrt_router/frontend/topology && npm ci && npx vite --port 5199
//   node scripts/readme_screenshots.cjs            # all pictures into docs/images/panel
//   node scripts/readme_screenshots.cjs dhcp urlaub # only these
//   node scripts/readme_screenshots.cjs cards      # the dashboard cards into docs/images/dashboard-cards
//
// The dashboard cards need the icons once: npm i --no-save @mdi/js (same folder as npm ci).
//
// With ImageMagick installed the pictures are reduced to 256 colours.
//
// Never point this at a real Home Assistant: the pictures show the invented
// data of the dev mocks only. Names, addresses and Wi-Fi names of the mock are
// replaced on the way into the browser, and the script stops if a picture would
// show a MAC address outside the example ranges.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { spawnSync } = require('child_process');

const BASE = process.env.BASE || 'http://localhost:5199/';
const OUT = process.env.OUT || path.join(__dirname, '..', 'docs', 'images', 'panel');

const DEVICES = {
  "Sarah's iPhone": 'Handy Anna', "Tom's MacBook": 'Laptop Ben', "Max's Android": 'Handy Ben',
  "Lisa's iPad": 'Tablet Familie', "Alex's MacBook": 'Laptop Anna', 'Work Laptop': 'Laptop Arbeit',
  'Guest Phone': 'Handy Besuch', 'Smart TV': 'Fernseher', 'Ring Doorbell': 'Türklingel',
  'Nest Thermostat': 'Thermostat', 'Hue Bridge': 'Lampen-Zentrale', 'Synology NAS': 'Netzwerkspeicher',
  'Chromecast 4K': 'TV-Stick',
};
const ROOMS = { router2: 'Wohnzimmer', 4: 'Obergeschoss', Mesh: 'Terrasse', Laden: 'Werkstatt', Eingang: 'Diele' };

/** Friendly invented names; `healthy` also lets every router and device answer. */
function exampleData(url, text, healthy) {
  if (!/\/src\/.*(mock|Mock|Fixture)/.test(url)) return text;
  let n = 0;
  let out = text
    .replace(/(["'])((?:[0-9a-f]{2}:){5}[0-9a-f]{2})\1/gi, (m, q, mac) =>
      /^(02:00|00:00:5e|aa:bb|de:ad)/i.test(mac) ? m : `${q}${exampleMac(mac)}${q}`)
    .replace(/\baP-?(router2|[0-9]|[A-ZÄÖÜ][a-zäöüß]+)\b/g, (_, room) => `Router ${ROOMS[room] || room}`);
  if (url.includes('/mockData')) {
    out = out
      .replace(/(id: ["']gw["'],\s*name: )["'][^"']+["']/, '$1"Hauptrouter"')
      .replace(/93\.184\.216\.34/g, '203.0.113.34')
      .replace(/\b10\.10\.10\./g, '192.0.2.')
      .replace(/ssid: ["'][^"']+["']/g, () => `ssid: "Beispiel-Heim${n++ ? '-5G' : ''}"`);
    for (const [from, to] of Object.entries(DEVICES)) out = out.split(from).join(to);
    if (healthy) {
      out = out.replace(/status: ["'](offline|warning)["']/g, 'status: "online"')
        .replace(/uplinkStale: true/g, 'uplinkStale: false').replace(/stale: true/g, 'stale: false')
        .replace(/signal: -7\d/g, 'signal: -61');
    }
  }
  return out;
}
const exampleMacs = [];
function exampleMac(mac) {
  if (!exampleMacs.includes(mac)) exampleMacs.push(mac);
  return `02:00:00:00:00:${(exampleMacs.indexOf(mac) + 1).toString(16).padStart(2, '0')}`;
}

const PC = [1280, 860];
const PHONE = [390, 844];
// q: the mocks to switch on; fold: the row of "Einfach" to open; act: what to tap before the picture.
// Long cards are cut at MAX_HEIGHT, so that the pictures fit side by side.
const MAX_HEIGHT = 900;
const tap = (...names) => async page => {
  for (const name of names) {
    await page.getByRole('button', { name }).or(page.getByText(name)).first().click();
    await page.waitForTimeout(900);
  }
};
const SHOTS = {
  einfach: { q: '?weeklymock&usagemock&nightmock', size: PC, healthy: true },
  'einfach-handy': { q: '?weeklymock&usagemock&nightmock', healthy: true },
  problem: { q: '?nomock' },
  topologie: { q: '?nomock', mode: 'expert', size: [1440, 900], healthy: true },
  freigaben: { q: '?openingsmock=edit', fold: 'Aus dem Internet erreichbar' },
  'freigaben-assistent': { q: '?openingsmock=edit', fold: 'Aus dem Internet erreichbar', act: tap(/Zugang (einrichten|anlegen|öffnen)|Neuer Zugang|Neue Freigabe/) },
  notfallblatt: { q: '?sheetmock=filled', fold: 'Notfallblatt', size: [820, 1180], act: tap('Blatt ansehen') },
  'was-waere-wenn': { q: '?whatifmock', fold: 'Router', act: tap('Was wäre ohne ihn?') },
  firewall: { q: '?firewallmock', fold: 'Netze trennen' },
  dhcp: { q: '?dhcpmock', fold: 'Adressen im Netz' },
  aenderungen: { q: '?changesmock', fold: 'Änderungen' },
  urlaub: { q: '?vacationmock', fold: 'Urlaubsmodus', act: tap('Urlaub vorbereiten') },
  'neue-geraete': { q: '?newmock', fold: 'Neue Geräte' },
  sorgenkinder: { q: '?troublemock', fold: 'Sorgenkinder' },
};

async function useExampleData(page, healthy) {
  await page.route(/\/src\/.*(mock|Mock|Fixture)/, async route => {
    const res = await route.fetch();
    await route.fulfill({ response: res, body: exampleData(route.request().url(), await res.text(), healthy) });
  });
}

/** Everything the page shows, shadow roots included; stops at a MAC address outside the example ranges. */
async function visibleText(page, name) {
  const text = await page.locator('body').evaluate(() => {
    const read = root => [...root.querySelectorAll('*')].map(e => (e.shadowRoot ? read(e.shadowRoot) : '')).join(' ') + (root.innerText || [...root.children].map(c => c.innerText || '').join(' '));
    return read(document);
  });
  const odd = (text.match(/(?:[0-9a-f]{2}:){5}[0-9a-f]{2}/gi) || []).filter(m => !/^(02:00|00:00:5e|aa:bb|de:ad)/i.test(m));
  if (odd.length) throw new Error(`${name}: unexpected MAC address in the picture`);
  return text;
}

async function take(browser, name, shot) {
  const [width, height] = shot.size || PHONE;
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, locale: 'de-DE', timezoneId: 'Europe/Berlin', reducedMotion: 'reduce' });
  await context.addInitScript(m => localStorage.setItem('openwrt-topology-view', m), shot.mode || 'simple');
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  await useExampleData(page, shot.healthy);
  await page.goto(BASE + shot.q);
  await page.locator('button, [role=tab]').filter({ hasText: /Experte|Topologie/ }).first().waitFor();
  await page.waitForTimeout(1500);
  let target = page;
  if (shot.fold) {
    const head = page.locator('.simple-fold__head').filter({ has: page.getByText(shot.fold, { exact: false }) }).first();
    target = page.locator('.simple-fold').filter({ has: page.getByText(shot.fold, { exact: false }) }).first();
    await head.click();
    await page.waitForTimeout(500);
  }
  if (shot.act) await shot.act(page);
  if (shot.fold) await page.setViewportSize({ width, height: 4000 });
  await page.waitForTimeout(300);
  const text = await visibleText(page, name);
  const box = shot.fold ? await target.boundingBox() : null;
  await page.screenshot({ path: path.join(OUT, `${name}.png`), ...(box && { clip: { ...box, height: Math.min(box.height, shot.max || MAX_HEIGHT) } }) });
  const file = path.join(OUT, `${name}.png`);
  spawnSync('convert', [file, '+dither', '-colors', '256', '-strip', `PNG8:${file}`]);
  if (process.env.TEXT) fs.writeFileSync(path.join(OUT, `${name}.txt`), text);
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await context.close();
}

// ── Dashboard cards ──
// Drawn on an empty page of the dev server, with the colours of Home
// Assistant's default theme and small stand-ins for its elements.
const CARDS_OUT = process.env.OUT || path.join(__dirname, '..', 'docs', 'images', 'dashboard-cards');
const FRONTEND = path.join(__dirname, '..', 'custom_components', 'openwrt_router', 'frontend', 'topology');
const MINI = 'openwrt-router-mini-card';
const BIG = 'openwrt-router-card';
const MAP = 'openwrt-topology-card';
const NEON = { view: 'expert', design: 'owl' };
const CARD_SHOTS = {
  klein: { width: 560, cards: [{ type: MINI }, { type: MINI, ...NEON }] },
  'gross-einfach': { width: 1216, cards: [{ type: BIG, title: 'Mein Netzwerk' }] },
  'gross-experte': {
    width: 1280,
    cards: [{ type: BIG, title: 'Mein Netzwerk', ...NEON, sections: ['search', 'status', 'problems', 'internet', 'wifi', 'routers', 'switches', 'top', 'weak', 'devices'] }],
  },
  'handy-suche': { width: 390, height: 844, dark: true, search: 'handy', cards: [{ type: BIG, title: 'Mein Netzwerk' }] },
  topologie: { width: 1084, cards: [{ type: MAP, title: 'Netzwerk-Topologie', ...NEON }] },
  'topologie-handy': { width: 390, cards: [{ type: MAP, title: 'Netzwerk-Topologie', design: 'owl' }] },
};
const THEME = {
  light: { page: '#fafafa', card: '#fff', text: '#141414', muted: '#5e5e5e', line: 'rgba(0,0,0,.12)', tile: '#e5e5e5', accent: '#009ac7' },
  dark: { page: '#111', card: '#1c1c1c', text: '#e1e1e1', muted: '#9b9b9b', line: 'rgba(225,225,225,.12)', tile: '#282828', accent: '#009ac7' },
};

/** Runs in the browser: short names and the values the panel mock leaves out. */
function cardData(data) {
  const short = name => name.replace(/^Router /, '');
  data.switchNodes.forEach(s => { s.label = 'Switch Keller'; });
  data.accessPoints.forEach((ap, i) => {
    ap.name = short(ap.name);
    if (ap.status === 'online') Object.assign(ap, { cpuLoad: 12 + i * 5 % 23, memUsage: 34 + i * 7 % 19 });
  });
  const ids = data.accessPoints.map(ap => ap.id);
  data.clients.forEach((c, i) => {
    if (c.randomMac) c.name = 'Saugroboter';
    if (c.name.startsWith('Google')) c.name = 'Lautsprecher Küche';
    if (i > 7) c.apId = ['gw', ...ids.slice(3)][i % (ids.length - 2)];
    c.connectedSince = (i * 37 % 16 + 1) * 540;
  });
  return data;
}

async function takeCards(browser, name, shot) {
  const icons = require(require.resolve('@mdi/js', { paths: [FRONTEND] }));
  const c = shot.dark ? THEME.dark : THEME.light;
  const context = await browser.newContext({ viewport: { width: shot.width, height: shot.height || 200 }, deviceScaleFactor: 2, locale: 'de-DE', timezoneId: 'Europe/Berlin', reducedMotion: 'reduce' });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  await useExampleData(page, false);
  await page.route(/\/src\/api\.ts/, async route => {
    const res = await route.fetch();
    const body = (await res.text()).replace(/(async function fetchTopologyData\([^)]*\) \{)/, `$1 return (${cardData})((await import('/src/mockData.ts')).MOCK_DATA);`);
    await route.fulfill({ response: res, body });
  });
  await page.route('**/cards-example', route => route.fulfill({
    contentType: 'text/html',
    body: `<!doctype html><html lang="de"><meta charset="utf-8"><style>
      html { --primary-text-color:${c.text}; --secondary-text-color:${c.muted}; --divider-color:${c.line}; --secondary-background-color:${c.tile};
        --primary-color:${c.accent}; --success-color:#43a047; --warning-color:#ffa600; --error-color:#db4437; --card:${c.card}; }
      body { margin:0; padding:8px; background:${c.page}; font-family:Roboto,Arial,sans-serif; display:grid; gap:12px; grid-template-columns:repeat(${shot.cards.length},minmax(0,1fr)); }
      </style><body></body></html>`,
  }));
  await page.goto(new URL('cards-example', BASE).href);
  await page.evaluate(async ({ cards, icons: paths }) => {
    customElements.define('ha-icon', class extends HTMLElement {
      connectedCallback() {
        const key = `mdi${this.getAttribute('icon').slice(4).split('-').map(w => w[0].toUpperCase() + w.slice(1)).join('')}`;
        this.style.cssText = 'display:inline-flex;width:var(--mdc-icon-size,24px);height:var(--mdc-icon-size,24px)';
        this.innerHTML = `<svg viewBox="0 0 24 24" fill="currentColor" width="100%" height="100%"><path d="${paths[key] || ''}"></path></svg>`;
        if (!paths[key]) throw new Error(`icon ${key}`);
      }
    });
    customElements.define('ha-card', class extends HTMLElement {
      connectedCallback() {
        if (!this.classList.contains('owl')) this.style.cssText = 'background:var(--card);border:1px solid var(--divider-color)';
        this.style.borderRadius = '12px';
      }
    });
    customElements.define('home-assistant', class extends HTMLElement {});
    await import('/src/cards/index.ts');
    await Promise.all(cards.map(x => customElements.whenDefined(x.type)));
    for (const config of cards) {
      const el = document.createElement(config.type);
      el.setConfig({ ...config, type: `custom:${config.type}` });
      document.body.append(el);
      el.hass = { language: 'de', states: {}, devices: {}, entities: {} };
    }
  }, { cards: shot.cards, icons: { ...icons } });
  await page.waitForTimeout(1200);
  if (shot.search) await page.getByRole('searchbox').fill(shot.search);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(300);
  const text = await visibleText(page, name);
  const file = path.join(CARDS_OUT, `${name}.jpg`);
  await page.screenshot({ path: file, type: 'jpeg', quality: 88, fullPage: !shot.height });
  if (process.env.TEXT) fs.writeFileSync(path.join(CARDS_OUT, `${name}.txt`), text);
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await context.close();
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const wanted = process.argv.slice(2);
  const browser = await chromium.launch();
  const cards = wanted[0] === 'cards';
  const jobs = Object.entries(cards ? CARD_SHOTS : SHOTS)
    .filter(([n]) => (cards ? wanted.length === 1 : !wanted.length) || wanted.includes(n));
  const results = [];
  for (let i = 0; i < jobs.length; i += 4) {
    results.push(...await Promise.allSettled(jobs.slice(i, i + 4).map(([n, s]) => (cards ? takeCards : take)(browser, n, s))));
  }
  await browser.close();
  results.forEach((r, i) => console.log(jobs[i][0], r.status === 'fulfilled' ? 'ok' : String(r.reason).split('\n')[0]));
  if (results.some(r => r.status === 'rejected')) process.exit(1);
})();
