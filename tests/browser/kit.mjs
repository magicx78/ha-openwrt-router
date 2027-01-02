// Shared helpers of the browser tests (docs/browser-tests.md).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';

let chromium;
try {
  ({ chromium } = createRequire(import.meta.url)('playwright'));
} catch {
  console.error('Playwright is missing: npm i -g playwright && npx playwright install chromium, with NODE_PATH set to $(npm root -g)');
  process.exit(2);
}
export const SRC = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'custom_components', 'openwrt_router', 'frontend', 'topology', 'src');
export const fixture = path => JSON.parse(readFileSync(join(SRC, path), 'utf8'));
export const launch = () => chromium.launch();

const PHONE = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true };
const DESKTOP = { viewport: { width: 1280, height: 900 } };

let browser;
before(async () => { browser = await launch(); });
after(async () => { await browser?.close(); });

/** Vite's own connection for live reloading; no part of the panel. */
const DEV_SERVER = /^\[vite\]|WebSocket connection to 'ws:\/\/127\.0\.0\.1/;

/** The German panel and, where the run started one, the English one (`BASE_EN`, run.mjs). */
const BASES = { de: process.env.BASE, en: process.env.BASE_EN };
const ownHosts = Object.values(BASES).filter(Boolean).map(base => new URL(base).host);
const ownApi = url => ownHosts.includes(url.host) && url.pathname.startsWith('/api/');
/** Pages opened with openInHa: only there the answers of /api/ are made up. */
const inHa = new WeakSet();

/**
 * One flow: a fresh browser window per test. It fails when the page throws,
 * logs an error, asks for anything outside this computer, or (on a phone)
 * can be pushed sideways at the end.
 */
export function flow(name, { phone = false, view = phone ? 'simple' : 'expert', width, lang = 'de' } = {}, steps) {
  test(name, { timeout: 90_000 }, async () => {
    const size = phone ? PHONE : DESKTOP;
    const context = await browser.newContext({
      ...size, ...(width ? { viewport: { ...size.viewport, width } } : {}), locale: lang === 'en' ? 'en-GB' : 'de-DE', timezoneId: 'Europe/Berlin', reducedMotion: 'reduce', acceptDownloads: true,
    });
    context.setDefaultTimeout(15_000);
    const wrong = [];
    try {
      await context.addInitScript(v => {
        if (v) localStorage.setItem('openwrt-topology-view', v);
      }, view);
      const page = await context.newPage();
      // on the window, not the page: a route of the page never takes its place
      await context.route(url => url.protocol.startsWith('http') && !ownHosts.includes(url.host), route => {
        wrong.push(`request to ${new URL(route.request().url()).host}`);
        return route.abort();
      });
      page.on('pageerror', e => wrong.push(`page error: ${e.message}`));
      page.on('console', m => {
        if (m.type() !== 'error' || DEV_SERVER.test(m.text())) return;
        // the browser itself reports each refused answer; what the person sees of it is checked in the flow
        if (inHa.has(page) && m.text().startsWith('Failed to load resource') && ownApi(new URL(m.location().url))) return;
        wrong.push(`console: ${m.text().slice(0, 300)}`);
      });
      await steps(page);
      if (phone) await noSideScroll(page);
      assert.deepEqual(wrong, []);
    } finally {
      await context.close();
    }
  });
}

/** Opens the panel with its example data; `query` picks the examples (src/main.tsx). */
export async function open(page, query = '') {
  await page.goto(process.env.BASE + (query ? `?${query}` : ''));
}

// ── Ansicht „Einfach“ ────────────────────────────────────────────────────

/** Opens one line of „Einfach“ and returns it. */
export async function fold(page, title) {
  const line = page.locator('.simple-fold').filter({ has: page.locator('.simple-fold__title', { hasText: title }) });
  await line.locator('.simple-fold__head').click();
  await line.locator('.simple-fold__body').waitFor();
  return line;
}

// ── Ansicht „Experte“ ────────────────────────────────────────────────────

/** Chooses an entry of the main navigation. */
export async function nav(page, name) {
  await page.getByRole('button', { name, exact: true }).first().click();
}

/** Opens a tab under „Enterprise“, whatever group it is in, and returns its content. */
export async function tab(page, title) {
  await nav(page, 'Enterprise');
  const wanted = page.locator('.ent-tabs').getByRole('tab', { name: title, exact: true });
  for (const group of await page.locator('.ent-groups button').all()) {
    if (await wanted.count()) break;
    await group.click();
  }
  await wanted.click();
  return page.getByRole('tabpanel').filter({ hasNot: page.locator('.ent-groups') }).first();
}

/** Presses Tab until `target` has the focus, as somebody without a mouse would. */
export async function tabTo(page, target, most = 150) {
  for (let i = 0; i < most; i++) {
    await page.keyboard.press('Tab');
    if (await target.evaluate(el => el.getRootNode().activeElement === el)) return;
  }
  assert.fail(`not reached with ${most} times Tab: ${target}`);
}

// ── Prüfungen ────────────────────────────────────────────────────────────

export async function sees(where, ...texts) {
  for (const text of texts) await where.getByText(text).filter({ visible: true }).first().waitFor();
}

/** The page itself and the area that scrolls inside it (the panel scrolls there, never the page). */
export async function noSideScroll(page) {
  const areas = [page.locator('html'), ...await page.locator('.simple-main, .topo-view').filter({ visible: true }).all()];
  for (const area of areas) {
    const [name, wide, room] = await area.evaluate(el => [el.className || 'html', el.scrollWidth, el.clientWidth]);
    assert.ok(wide <= room, `${name} is ${wide} px wide in a room of ${room} px`);
  }
}

/** Waits for the download a click starts and returns name and text. */
export async function download(page, click) {
  const [file] = await Promise.all([page.waitForEvent('download'), click()]);
  return { name: file.suggestedFilename(), text: readFileSync(await file.path(), 'utf8') };
}

// ── Das echte Panel-Element mit nachgestelltem Home Assistant ────────────

/**
 * Opens the real element the way Home Assistant does: with a login token and
 * the HTTP routes of the integration. `answers` maps a route below /api/ to a
 * body, to `{ status, body }`, to `LOST`, or to a function of the URL and the
 * request, which may return a promise. A key that ends in `/*` stands for all
 * routes below it. A route that is not listed answers 404, like a
 * module that is not there. `lang: 'en'` opens the English panel.
 */
export async function openInHa(page, answers, { admin = true, lang = 'de' } = {}) {
  assert.ok(BASES[lang], `no panel in "${lang}" was started`);
  inHa.add(page);
  await page.route('**/ha-example', route => route.fulfill({
    contentType: 'text/html',
    body: `<!doctype html><html lang="${lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
      <body style="margin:0;height:100vh"><script type="module">
      import R from '/@react-refresh'; R.injectIntoGlobalHook(window);
      window.$RefreshReg$ = () => {}; window.$RefreshSig$ = () => t => t; window.__vite_plugin_react_preamble_installed__ = true;
      await import('/src/main.tsx');
      const panel = document.createElement('openwrt-topology-panel-${lang}');
      panel.hass = { language: '${lang}', user: { is_admin: ${admin} }, auth: { data: { access_token: 'example' }, refreshAccessToken: async () => {} },
        // as Home Assistant does it: a request with the token, a refused one rejects with its status
        callApi: async (method, path, body) => {
          const answer = await fetch('/api/' + path, { method, headers: { Authorization: 'Bearer example' }, body: body === undefined ? undefined : JSON.stringify(body) });
          if (!answer.ok) throw { error: 'Response error: ' + answer.status, status_code: answer.status, body: await answer.json().catch(() => null) };
          return answer.json();
        } };
      document.body.append(panel);
      </script></body></html>`,
  }));
  await page.route(ownApi, async route => {
    const url = new URL(route.request().url());
    const path = url.pathname.slice('/api/'.length);
    // `some/route/*` answers every route below it that has no answer of its own
    let answer = path in answers ? answers[path] : Object.entries(answers).find(([key]) => key.endsWith('/*') && path.startsWith(key.slice(0, -1)))?.[1];
    // a function may take its time (a promise): that is an answer that comes late, or never
    if (typeof answer === 'function') answer = await answer(url, route.request());
    if (answer === undefined) return route.fulfill({ status: 404, json: { message: 'not found' } });
    // the connection breaks before an answer comes back
    if (answer === LOST) return route.abort('connectionreset');
    const own = answer !== null && typeof answer === 'object' && typeof answer.status === 'number';
    return route.fulfill({ status: own ? answer.status : 200, json: own ? answer.body : answer });
  });
  await page.goto(`${BASES[lang]}ha-example`);
}

/** As an answer in `openInHa`: the request leaves, the connection breaks, nothing comes back. */
export const LOST = Symbol('connection lost');

export const SNAPSHOT = fixture('utils/gatewaySnapshot.json');

/**
 * Waits (in real time) until `check` holds: a request reaches the test a moment after the page sent it.
 * `check` may return a promise (`locator.isEnabled()`): its result counts, and the next check starts only
 * after it. A check that throws or is refused ends the waiting at once, with its reason.
 */
export async function until(check, what, { within = 5_000 } = {}) {
  const end = performance.now() + within;
  const late = Symbol('no answer');
  for (;;) {
    let timer;
    // at least half a second for an answer, also when the computer paused and the time is already up
    const limit = new Promise(resolve => { timer = setTimeout(resolve, Math.max(end - performance.now(), 500), late); });
    let held;
    try {
      held = await Promise.race([check(), limit]);
    } catch (cause) {
      throw new Error(`failed while waiting for: ${what} (${cause?.message ?? cause})`, { cause });
    } finally {
      clearTimeout(timer);
    }
    if (held !== late && held) return;
    if (held === late || performance.now() >= end) assert.fail(`never happened: ${what} (within ${within} ms)`);
    await new Promise(resolve => setTimeout(resolve, 50));
  }
}

/** An answer that waits until the test lets it go: `late.answer` goes into `answers`, `late.send(body)` sends it. */
export function held() {
  let send;
  const body = new Promise(resolve => { send = resolve; });
  return { answer: () => body, send };
}
