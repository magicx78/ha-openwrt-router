#!/usr/bin/env node
/**
 * ux_audit.cjs — measures the panel in both views at five screen sizes.
 *
 * It opens the panel of the Vite dev server with invented example data, unfolds
 * every row of "Einfach", walks every area and Enterprise tab of "Experte", and
 * counts at each place:
 *
 *   overflow  elements beyond the right edge that cannot be scrolled to
 *   small     controls smaller than 24 x 24 px (WCAG 2.2 AA, target size)
 *   inline    explained words inside a sentence, smaller than 24 px (exempt in WCAG, counted apart)
 *   unnamed   buttons and links without a name
 *   nolabel   fields without a label (a placeholder is not one)
 *   fake      areas that react to a click but cannot be reached with Tab
 *   tiny      text smaller than 12 px
 *   jargon    technical words in "Einfach", with and without an explanation
 *
 * Usage (docs/panel-look.md, "Messen"):
 *
 *   scripts/test.sh frontend                      # once, installs node_modules
 *   (cd custom_components/openwrt_router/frontend/topology && npx vite --port 5199) &
 *   node scripts/ux_audit.cjs [--url http://127.0.0.1:5199] [--out result.json] [--shots dir] [--strict]
 *
 * --strict ends with status 1 when a check of STRICT finds something. Needs
 * Playwright with Chromium. Only invented data, never a real installation.
 */
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const arg = (name, fallback) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : fallback; };
const URL_BASE = arg('--url', 'http://127.0.0.1:5199');
const OUT = arg('--out', null);
const SHOTS = arg('--shots', null);
const STRICT_MODE = process.argv.includes('--strict');
/** Checks that must stay at zero; extend this list as the findings are fixed. */
const STRICT = ['unnamedN'];

const MOCKS = 'changesmock&choicemock&configmock&dhcpmock&diagmock&diagnosemock&firewallmock&firmwaremock&healmock=locked&layoutmock&linksmock&newmock&nightmock&openingsmock&pausemock&placementmock&replacemock&securitymock&selfhealingmock&sheetmock&switchmock&troublemock&usagemock&vacationmock&vpnmock&weeklymock&whatifmock&wifipassmock';
const VIEWPORTS = [[320, 640], [390, 844], [640, 360], [768, 1024], [1280, 800]];
const JARGON = ['DNS', 'DHCP', 'VLAN', 'RSSI', 'dBm', 'SSID', 'MAC', 'IP-Adresse', 'IPv6', 'WAN', 'LAN', 'Mesh', 'Uplink', 'Roaming', '802.11', 'Firewall', 'VPN', 'WireGuard', 'DynDNS', 'DuckDNS', 'Portfreigabe', 'Gateway', 'Firmware', 'Backup', 'UPnP', 'SSH', 'Kanal', 'MHz', 'GHz', 'Access Point', 'Switch', 'Ping', 'Jitter', 'Handshake', 'Port', 'Client', 'Traffic', 'Subnetz', 'Lease', 'NAT', 'Zone'];

/** Runs in the page. The panel lives in the shadow root of #root. */
function measure(JARGON, simple) {
  const root = document.querySelector('#root').shadowRoot;
  const W = window.innerWidth;
  const vis = e => { const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const deepVis = e => { for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const s = getComputedStyle(n); if (s.display === 'none' || s.visibility === 'hidden') return false; if (n.hasAttribute('hidden')) return false; } return vis(e); };
  const inHScroll = e => { for (let n = e.parentElement; n; n = n.parentElement) { const s = getComputedStyle(n); if (/auto|scroll/.test(s.overflowX) && n.scrollWidth > n.clientWidth + 1) return n; } return null; };
  const lab = e => (e.className && typeof e.className === 'string' ? e.tagName.toLowerCase() + '.' + e.className.split(' ').slice(0, 2).join('.') : e.tagName.toLowerCase());
  const out = {};
  // horizontal overflow
  const over = []; const hscroll = new Set();
  for (const e of root.querySelectorAll('*')) {
    if (!deepVis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > W + 1 || r.left < -1) { const sc = inHScroll(e); if (sc) hscroll.add(lab(sc)); else if (!e.closest('svg') ) over.push(lab(e) + ' r=' + Math.round(r.right)); }
  }
  out.overflow = [...new Set(over)].slice(0, 12); out.overflowN = over.length; out.hscroll = [...hscroll].slice(0, 12);
  // interactive
  const inter = [...root.querySelectorAll('button, a[href], input, select, textarea, [role=button], [role=tab], [role=switch], [role=checkbox], summary')].filter(deepVis);
  out.interactive = inter.length;
  const small = [], unnamed = [], nolabel = [], clipped = [];
  let inline = 0;
  for (const e of inter) {
    const r = e.getBoundingClientRect();
    if (r.right < 0 || r.left > W) continue;
    const name = (e.getAttribute('aria-label') || e.getAttribute('title') || e.textContent || e.getAttribute('placeholder') || e.value || '').trim();
    if ((r.width < 24 || r.height < 24) && e.classList.contains('term')) inline++;
    else if ((r.width < 24 || r.height < 24) && !(e.tagName === 'INPUT' && /checkbox|radio/.test(e.type) && e.closest('label'))) small.push(lab(e) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height) + ' "' + name.slice(0, 20) + '"');
    if (!name && !e.getAttribute('aria-labelledby')) { if (/INPUT|SELECT|TEXTAREA/.test(e.tagName)) { const l = e.closest('label') || (e.id && root.querySelector('label[for="' + e.id + '"]')); if (!l) nolabel.push(lab(e)); } else unnamed.push(lab(e)); }
    else if (/INPUT|SELECT|TEXTAREA/.test(e.tagName) && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby') && !e.getAttribute('title')) { const l = e.closest('label') || (e.id && root.querySelector('label[for="' + e.id + '"]')); if (!l) nolabel.push(lab(e) + '(ph)'); }
    if (e.tagName === 'BUTTON' && e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflow !== 'visible') clipped.push(lab(e) + ' "' + name.slice(0, 25) + '"');
  }
  out.small = [...new Set(small)].slice(0, 15); out.smallN = small.length; out.inlineN = inline;
  out.lt44 = inter.filter(e => { const r = e.getBoundingClientRect(); return r.height < 44 && r.width < 44; }).length;
  out.unnamed = [...new Set(unnamed)].slice(0, 15); out.unnamedN = unnamed.length;
  out.nolabel = [...new Set(nolabel)].slice(0, 15); out.nolabelN = nolabel.length;
  out.clipped = [...new Set(clipped)].slice(0, 10);
  // clickable non-semantic
  const fake = [];
  for (const e of root.querySelectorAll('div, span, li, tr, td, section, g, circle, rect')) {
    if (!deepVis(e)) continue;
    const s = getComputedStyle(e);
    if (s.cursor === 'pointer' && !e.closest('button, a, label, summary, [role=button], [role=tab], [tabindex]') && (!e.parentElement || getComputedStyle(e.parentElement).cursor !== 'pointer')) fake.push(lab(e));
  }
  out.fake = [...new Set(fake)].slice(0, 15); out.fakeN = fake.length;
  // tiny text
  const tiny = {}; 
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const jar = {}; let n;
  while ((n = tw.nextNode())) {
    const t = n.nodeValue.trim(); if (!t) continue; const p = n.parentElement; if (!p || !deepVis(p)) continue;
    if (p.closest('svg')) continue;
    const fs = parseFloat(getComputedStyle(p).fontSize);
    if (fs < 12) tiny[lab(p) + ' ' + fs] = (tiny[lab(p) + ' ' + fs] || 0) + 1;
    if (simple) for (const j of JARGON) { if (new RegExp('(^|[^A-Za-zÄÖÜäöü])' + j.replace('.', '\\.') + '($|[^a-zäöü])').test(t)) { const g = p.closest('[class*=gloss], [class*=term]'); const k = j + (g ? ' (erklärt)' : ''); jar[k] = (jar[k] || 0) + 1; } }
  }
  out.tiny = Object.entries(tiny).sort((a, b) => b[1] - a[1]).slice(0, 12);
  out.jargon = jar;
  out.headings = [...root.querySelectorAll('h1,h2,h3,h4')].filter(deepVis).map(h => h.tagName).join(' ').slice(0, 200);
  out.live = root.querySelectorAll('[role=status],[role=alert],[aria-live]').length;
  out.dialogs = [...root.querySelectorAll('[role=dialog],dialog')].filter(deepVis).map(d => lab(d) + ' modal=' + d.getAttribute('aria-modal') + ' label=' + !!(d.getAttribute('aria-label') || d.getAttribute('aria-labelledby')));
  out.lang = document.documentElement.lang;
  return out;
}

const run = (page, simple) => page.evaluate(new Function('args', `return (${measure.toString()})(args[0], args[1])`), [JARGON, simple]);

async function open(browser, w, h, view, admin, errors) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, hasTouch: w < 800 });
  page.on('pageerror', e => errors.push(`${view} ${w}: ${e.message}`));
  await page.addInitScript(v => localStorage.setItem('openwrt-topology-view', v), view);
  await page.goto(`${URL_BASE}/?${MOCKS}${admin ? '' : '&nonadmin'}`);
  await page.waitForTimeout(2500);
  return page;
}

const shot = async (page, name) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: path.join(SHOTS, `${name}.png`) }); } };
const slug = s => s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40);

(async () => {
  const browser = await chromium.launch();
  const rows = [];
  const errors = [];
  for (const [w, h] of VIEWPORTS) {
    for (const admin of [true, false]) {
      const who = admin ? 'admin' : 'user';
      // "Einfach": first as it opens, then with every row unfolded.
      let page = await open(browser, w, h, 'simple', admin, errors);
      rows.push({ view: 'simple', page: 'geschlossen', w, h, admin, ...(await run(page, true)) });
      for (const head of await page.locator('.simple-fold__head').all()) {
        if (!(await head.isVisible())) continue;
        if ((await head.getAttribute('aria-expanded')) !== 'true') await head.click({ timeout: 2000 }).catch(e => errors.push(`fold: ${e.message.slice(0, 80)}`));
      }
      await page.waitForTimeout(1500);
      rows.push({ view: 'simple', page: 'alle offen', w, h, admin, ...(await run(page, true)) });
      await shot(page, `simple-${w}-${who}`);
      await page.close();
      if (!admin && w !== 390) continue;
      // "Experte": every area of the navigation, every tab below "Enterprise".
      page = await open(browser, w, h, 'expert', admin, errors);
      const navs = await page.locator('.sidebar-nav button, .sidebar-nav a').all();
      for (let i = 0; i < navs.length; i++) {
        const label = ((await navs[i].getAttribute('aria-label')) || (await navs[i].getAttribute('title')) || (await navs[i].textContent()) || `nav${i}`).trim();
        await navs[i].click({ timeout: 2000 }).catch(e => errors.push(`nav ${label}: ${e.message.slice(0, 80)}`));
        await page.waitForTimeout(900);
        const groups = await page.locator('.ent-groups button').all();
        if (!groups.length) {
          rows.push({ view: 'expert', page: label, w, h, admin, ...(await run(page, false)) });
          await shot(page, `expert-${w}-${who}-${slug(label)}`);
          continue;
        }
        for (const group of groups) {
          const groupLabel = (await group.textContent()).trim();
          await group.click({ timeout: 2000 }).catch(e => errors.push(`group ${groupLabel}: ${e.message.slice(0, 80)}`));
          await page.waitForTimeout(300);
          for (const tab of await page.locator('.ent-tabs [role=tab]').all()) {
            const tabLabel = (await tab.textContent()).trim();
            await tab.click({ timeout: 2000 }).catch(e => errors.push(`tab ${tabLabel}: ${e.message.slice(0, 80)}`));
            await page.waitForTimeout(1100);
            rows.push({ view: 'expert', page: `Enterprise / ${groupLabel} / ${tabLabel}`, w, h, admin, ...(await run(page, false)) });
            await shot(page, `expert-${w}-${who}-${slug(groupLabel)}-${slug(tabLabel)}`);
          }
        }
      }
      await page.close();
    }
  }
  await browser.close();

  if (OUT) fs.writeFileSync(OUT, JSON.stringify({ rows, errors }, null, 1));
  const CHECKS = ['overflowN', 'smallN', 'inlineN', 'unnamedN', 'nolabelN', 'fakeN'];
  console.log(`${rows.length} Messungen, ${errors.length} Fehler beim Durchgehen`);
  for (const view of ['simple', 'expert']) {
    const mine = rows.filter(r => r.view === view);
    console.log(`\n${view === 'simple' ? 'Einfach' : 'Experte'}: ${mine.length} Stellen`);
    for (const check of CHECKS) {
      const hit = mine.filter(r => r[check] > 0);
      const worst = hit.sort((a, b) => b[check] - a[check])[0];
      console.log(`  ${check.replace(/N$/, '').padEnd(9)} ${String(hit.length).padStart(3)} Stellen${worst ? `, am meisten: ${worst[check]} in „${worst.page}“ bei ${worst.w} px` : ''}`);
    }
  }
  for (const e of [...new Set(errors)].slice(0, 10)) console.log(`Fehler: ${e}`);
  if (STRICT_MODE) {
    const bad = rows.filter(r => STRICT.some(c => r[c] > 0));
    for (const r of bad.slice(0, 20)) console.log(`STRICT: ${r.view} ${r.w} px „${r.page}“: ${STRICT.filter(c => r[c] > 0).map(c => `${c}=${r[c]}`).join(', ')}`);
    if (bad.length || errors.length) process.exit(1);
  }
})();
