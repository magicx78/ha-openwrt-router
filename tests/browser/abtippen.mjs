// Taps through the view "Experte" area by area and keeps a state file, so a
// run that was interrupted goes on where it stopped (docs/browser-tests.md,
// "Abtippen"). Invented example data only: every backend is the panel's own
// example (…mock), nothing here talks to a router or to Home Assistant.
//
//   node tests/browser/abtippen.mjs                       de, 1280 px, all areas
//   node tests/browser/abtippen.mjs --lang en --width 360
//   node tests/browser/abtippen.mjs --area Firewall       only areas with this word
//   node tests/browser/abtippen.mjs --report              what the state file says
//   --state <file>   default ~/.cache/ha-openwrt-router/abtippen/<lang>-<width>.json
//   --workers <n>    pages at the same time (default 4)
//   --fresh          forget the state file and start again
//   --most <a,b,c>   controls per level before the rest is written down as open (default 80,8,4)
//   --budget <n>     inputs per area before the rest is written down as open (default 400)
//
// For every button, switch, checkbox and fold of an area:
//   1  one tap             calls to the backend, what opens, errors of the page
//   2  two taps (120 ms)   never the same writing call twice
//   3  keyboard            Enter or Space does what the tap does; then the
//                          dialog closes (Escape, "Abbrechen" …) and sends nothing
//   4  refused             the backend refuses the writing call: a message, no crash
// What opens after a tap is tapped the same way (three levels).
//
// After each area the state file is written: revision, language, width, every
// dialog with its last action and result, and the cases still open. An area
// counts as done only for the same revision of the panel's source. "fertig"
// means tapped through, not faultless: findings and open cases are named in the
// report and at the end of the run, which then ends with code 1.
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { createServer as createNetServer } from 'node:net';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { launch } from './kit.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const PANEL = join(HERE, '..', '..', 'custom_components', 'openwrt_router', 'frontend', 'topology');

const args = process.argv.slice(2);
const flag = name => args.includes(`--${name}`);
const value = (name, fallback) => (args.includes(`--${name}`) ? args[args.indexOf(`--${name}`) + 1] : fallback);
const LANG = value('lang', 'de');
const WIDTH = Number(value('width', '1280'));
const WORKERS = Number(value('workers', '4'));
const AREA = value('area', '');
const BUDGET = Number(value('budget', '400'));
const STATE = value('state', join(homedir(), '.cache', 'ha-openwrt-router', 'abtippen', `${LANG}-${WIDTH}.json`));

/** Every example backend the panel has (src/**: `…mock` in the address). */
const MOCKS = 'changesmock&choicemock&configmock&dhcpmock&diagmock&diagnosemock&firewallmock&firmwaremock&healmock=locked&layoutmock&linksmock&newmock&nightmock&openingsmock&pausemock&placementmock&replacemock&securitymock&selfhealingmock&sheetmock&switchmock&troublemock&usagemock&vacationmock&vpnmock&weeklymock&whatifmock&wifipassmock&helpmock&logmock';
const DELAY = 150, SETTLE = 900;
/** How many controls per level; more of the same name than two are one kind. */
const MOST = value('most', '80,8,4').split(',').map(Number);
const READ = ['load', 'list', 'get', 'status', 'overview', 'summary', 'page', 'settings', 'info', 'read', 'current', 'fetch', 'versions', 'router', 'drift', 'approvals', 'events', 'incidents', 'clients', 'detail', 'plans', 'actions', 'trouble', 'show', 'check', 'compare', 'preview', 'look', 'state', 'report', 'history', 'timeline', 'diff', 'sessions', 'marks', 'neighbours', 'tuning', 'choice', 'week', 'usage', 'peers', 'forwards', 'openings'];
/** Reads whose name says nothing (config: the state of the encryption). */
const READ_ONLY = ['encryption'];
const isRead = m => READ_ONLY.includes(m) || READ.some(r => m.toLowerCase().startsWith(r));
const CLOSER = /^(Abbrechen|Schließen|Zurück|Nein|Nicht jetzt|Fertig|Cancel|Close|Back|No|Not now|Done|✕|×|x)$/i;

// ── revision ─────────────────────────────────────────────────────────────
function sourceHash() {
  const hash = createHash('sha256');
  const walk = dir => {
    for (const name of readdirSync(dir).sort()) {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) walk(path);
      else if (!name.includes('.test.')) hash.update(name).update(readFileSync(path));
    }
  };
  walk(join(PANEL, 'src'));
  walk(join(PANEL, 'i18n'));
  return hash.digest('hex').slice(0, 16);
}
const git = (...a) => { try { return execFileSync('git', ['-C', HERE, ...a], { encoding: 'utf8' }).trim(); } catch { return 'unknown'; } };
const HEAD = { revision: git('rev-parse', 'HEAD'), source: sourceHash(), lang: LANG, width: WIDTH };

function readState() {
  if (flag('fresh') || !existsSync(STATE)) return { ...HEAD, areas: {} };
  const old = JSON.parse(readFileSync(STATE, 'utf8'));
  const same = ['revision', 'source', 'lang', 'width'].every(k => old[k] === HEAD[k]);
  if (!same) {
    console.error(`Der Stand ist ein anderer (${old.revision?.slice(0, 8)} ${old.source} → ${HEAD.revision.slice(0, 8)} ${HEAD.source}): alle Bereiche werden neu geprüft.`);
    return { ...HEAD, areas: {}, replaced: { revision: old.revision, source: old.source, updated: old.updated } };
  }
  return old;
}
function writeState(state) {
  mkdirSync(dirname(STATE), { recursive: true });
  state.updated = new Date().toISOString();
  writeFileSync(`${STATE}.tmp`, JSON.stringify(state, null, 1));
  renameSync(`${STATE}.tmp`, STATE);
}

/** "fertig" says that an area was tapped through; what it found is said here. */
function verdict(areas) {
  const sum = key => areas.reduce((n, a) => n + a[key].length, 0);
  const marked = areas.filter(a => a.findings.length + a.open.length > 0);
  if (!marked.length) return 'Kein Befund und kein offener Fall in den getippten Bereichen.';
  return `${sum('findings')} Befunde und ${sum('open')} offene Fälle, nicht abgeschlossen: ${marked.map(a => `${a.name} (${a.findings.length} Befunde, ${a.open.length} offen)`).join(', ')}`;
}

// ── report ───────────────────────────────────────────────────────────────
function report(state) {
  const areas = Object.values(state.areas);
  const out = [];
  out.push(`Stand ${state.revision?.slice(0, 8)} (Quelltext ${state.source}), Sprache ${state.lang}, Breite ${state.width} px, zuletzt ${state.updated ?? 'nie'}`);
  const done = areas.filter(a => a.status === 'fertig');
  out.push(`${done.length} von ${state.order?.length ?? areas.length} Bereichen fertig, ${done.reduce((n, a) => n + a.inputs, 0)} Eingaben, ${done.reduce((n, a) => n + a.dialogs.length, 0)} Dialoge oder Aufklappbereiche`);
  const waiting = (state.order ?? []).filter(n => state.areas[n]?.status !== 'fertig');
  if (waiting.length) out.push(`Noch nicht getippt: ${waiting.join(', ')}`);
  out.push(verdict(done));
  out.push('', '| Bereich | Knöpfe | Eingaben | Dialoge | Befunde | Hinweise | Offen | Letzte Aktion |', '|---|---|---|---|---|---|---|---|');
  for (const a of done) out.push(`| ${a.name} | ${a.controls} | ${a.inputs} | ${a.dialogs.length} | ${a.findings.length} | ${a.notes.length} | ${a.open.length} | ${a.lastAction} |`);
  for (const [title, key] of [['Befunde', 'findings'], ['Hinweise', 'notes'], ['Offene Fälle', 'open']]) {
    out.push('', `## ${title}`);
    for (const a of done) for (const f of a[key]) out.push(`- ${a.name} › ${f.path}: ${f.what}`);
  }
  out.push('', '## Dialoge und Aufklappbereiche');
  for (const a of done) for (const d of a.dialogs) out.push(`- ${a.name} › ${d.path}${d.title ? ` („${d.title}“)` : ''}: ${d.kind}, ${d.close}; ${d.result}`);
  return out.join('\n');
}
if (flag('report')) {
  console.log(report(readState()));
  process.exit(0);
}

// ── the page ─────────────────────────────────────────────────────────────
/** Wraps every example backend: counts each call and answers it late, or refuses the writing ones. */
const count = { name: 'tap-count-calls', enforce: 'pre', transform(code, id) {
  if (!/[Mm]ock\w*\.ts$/.test(id.split('?')[0])) return null;
  const names = [...code.matchAll(/^export function (\w*Api)\(/gm)].map(m => m[1]);
  if (!names.length) return null;
  let out = code;
  for (const n of names) out = out.replace(`export function ${n}(`, `function __o_${n}(`);
  out += names.map(n => `\nexport function ${n}(...a: any[]) { const w = (globalThis as any).__wrapApi; const r = (__o_${n} as any)(...a); return w ? w('${n}', r) : r; }`).join('');
  return out;
} };

function init([delay, read, only]) {
  localStorage.setItem('openwrt-topology-view', 'expert');
  window.__calls = [];
  window.__refuse = false;
  const isRead = m => only.includes(m) || read.some(r => m.toLowerCase().startsWith(r));
  window.__wrapApi = (api, obj) => {
    if (!obj || typeof obj !== 'object') return obj;
    return new Proxy(obj, { get(t, k) {
      const v = t[k];
      if (typeof v !== 'function') return v;
      return (...a) => {
        const r = v.apply(t, a);
        // only what answers later is a request (isAdmin() and the like answer at once)
        if (!r || typeof r.then !== 'function') return r;
        if (window.__refuse && !isRead(String(k))) {
          window.__calls.push({ api, m: String(k), a: '', refused: true });
          r.catch(() => {});
          return new Promise((_, no) => setTimeout(() => no(Object.assign(new Error('refused by the test'), { status: 500 })), delay));
        }
        let s; try { s = JSON.stringify(a).slice(0, 200); } catch { s = '?'; }
        window.__calls.push({ api, m: String(k), a: s });
        r.catch(() => {});
        return new Promise(res => setTimeout(res, delay)).then(() => r);
      };
    } });
  };
}

/** Runs in the page: what somebody can tap now, each with a stable key; what is open; where the focus is. */
function look(frame) {
  const root = document.querySelector('#root').shadowRoot;
  const CHROME = '.sidebar-item, .sidebar-toggle, .status-bar__simple, .simple-fold__head, .ent-groups button, .ent-tabs [role=tab], .term, .status-bar__action';
  const seen = new Map();
  const keys = [];
  const shown = e => {
    const r = e.getBoundingClientRect();
    const s = getComputedStyle(e);
    // A closed fold-out (<details>) keeps a box for what is inside: only
    // checkVisibility says that nobody can see or tap it.
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && (e.checkVisibility?.() ?? true);
  };
  for (const e of root.querySelectorAll('button, [role=button], [role=switch], input[type=checkbox], summary')) {
    e.removeAttribute('data-tap');
    if (e.matches(CHROME) || e.disabled || e.getAttribute('aria-disabled') === 'true' || !shown(e)) continue;
    // the bars around every area are tapped once, in the first area
    if (!frame && e.closest('.global-footer, .status-bar, .topo-sidebar')) continue;
    let name = (e.getAttribute('aria-label') || e.innerText || e.getAttribute('title') || '').trim().replace(/\s+/g, ' ').slice(0, 50);
    // a line of the log begins with its time, and the example data move with the clock
    name = name.replace(/^\d{1,2}:\d{2}(:\d{2})? /, '');
    if (e.tagName === 'INPUT') name = 'check:' + (e.closest('label')?.innerText || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 44);
    const base = `${e.tagName.toLowerCase()}|${name}`;
    const k = seen.get(base) ?? 0;
    seen.set(base, k + 1);
    const key = `${base}|${k}`;
    e.setAttribute('data-tap', key);
    keys.push(key);
  }
  const box = [...root.querySelectorAll('[role=dialog], [role=alertdialog], dialog[open], [aria-modal=true]')].find(shown) ?? null;
  const by = box?.getAttribute('aria-labelledby');
  const title = box ? (box.getAttribute('aria-label') || (by && root.getElementById(by)?.innerText) || box.querySelector('h1, h2, h3, h4')?.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 60) : '';
  const active = root.activeElement;
  const said = [...root.querySelectorAll('[role=alert], [role=status], .action-note, .error-note')].filter(shown).map(e => e.innerText.trim().replace(/\s+/g, ' ').slice(0, 90)).filter(Boolean);
  const first = e => (e?.innerText ?? '').split('\n')[0].trim();
  return {
    keys, dialog: box !== null, title, said,
    where: [(root.querySelector('.sidebar-item.active .sidebar-item__label')?.textContent ?? '').trim() || first(root.querySelector('.sidebar-item.active')), first(root.querySelector('.ent-tabs [role=tab][aria-selected=true]'))].filter(Boolean).join(' › '),
    focus: active ? (active.getAttribute('data-tap') ?? active.tagName.toLowerCase()) : 'none',
    focusInDialog: Boolean(box && active && box.contains(active)),
  };
}

const freePort = () => new Promise((resolve, reject) => {
  const probe = createNetServer().on('error', reject).listen(0, '127.0.0.1', () => {
    const { port } = probe.address();
    probe.close(() => resolve(port));
  });
});
const { createServer } = await import(pathToFileURL(join(PANEL, 'node_modules', 'vite', 'dist', 'node', 'index.js')));
const port = await freePort();
const server = await createServer({
  root: PANEL, mode: LANG === 'en' ? 'en' : 'development', logLevel: 'warn', plugins: [count],
  cacheDir: join(PANEL, 'node_modules', `.vite-tap-${LANG}`),
  server: { host: '127.0.0.1', port, strictPort: true, watch: null },
});
await server.listen();
const BASE = `http://127.0.0.1:${port}/`;
const browser = await launch();

async function fresh() {
  const context = await browser.newContext({ viewport: { width: WIDTH, height: 900 }, locale: LANG === 'en' ? 'en-GB' : 'de-DE', timezoneId: 'Europe/Berlin', reducedMotion: 'reduce' });
  context.setDefaultTimeout(8_000);
  await context.addInitScript(init, [DELAY, READ, READ_ONLY]);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e.message).slice(0, 200)));
  page.on('dialog', d => d.accept().catch(() => {}));
  await page.goto(`${BASE}?${MOCKS}`);
  await page.locator('.sidebar-item').first().waitFor({ timeout: 60_000 });
  await page.waitForTimeout(600);
  return { context, page, errors };
}
async function reach(page, area) {
  for (const step of area.steps) {
    // a narrow window keeps the list of areas behind a button
    const target = page.locator(step.sel).nth(step.nth);
    if (!(await target.isVisible()) && await page.locator('.sidebar-toggle').count()) await page.locator('.sidebar-toggle').first().click();
    await target.click();
    await page.waitForTimeout(350);
  }
  await page.waitForTimeout(SETTLE);
}
const byKey = (page, key) => page.locator(`[data-tap=${JSON.stringify(key)}]`).first();
const callsOf = page => page.evaluate(() => window.__calls.slice());

/** Reaches the area, taps `path` once each and hands the page to `act` with the last control ready. */
async function trial(area, path, last, act) {
  const { context, page, errors } = await fresh();
  try {
    await reach(page, area);
    for (const key of path) {
      if (!(await page.evaluate(look, area.frame)).keys.includes(key)) return { lost: key };
      await byKey(page, key).click();
      await page.waitForTimeout(SETTLE);
    }
    const before = await page.evaluate(look, area.frame);
    if (!before.keys.includes(last)) return { lost: last };
    const el = byKey(page, last);
    await el.scrollIntoViewIfNeeded();
    const first = (await callsOf(page)).length;
    const rest = await act(page, el, before);
    return { before: before.keys, where: before.where, calls: (await callsOf(page)).slice(first), errors, ...rest };
  } catch (err) {
    return { error: String(err.message).split('\n')[0].slice(0, 160) };
  } finally {
    await context.close();
  }
}

const tap = (area, twice) => async (page, el) => {
  const box = await el.boundingBox();
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  await page.mouse.click(x, y);
  // two real taps 120 ms apart at the same place, as a nervous finger does
  if (twice) { await page.waitForTimeout(120); await page.mouse.click(x, y); }
  await page.waitForTimeout(SETTLE);
  return { after: await page.evaluate(look, area.frame) };
};

/** Enter or Space on the control; then what opened is closed again. */
const keys = (area, last) => async (page, el, before) => {
  const kind = await el.evaluate(e => (e.tagName === 'INPUT' || e.getAttribute('role') === 'switch' ? 'Space' : 'Enter'));
  await el.focus();
  await page.keyboard.press(kind);
  await page.waitForTimeout(SETTLE);
  const after = await page.evaluate(look, area.frame);
  const opened = after.keys.filter(k => !before.keys.includes(k));
  if (opened.length === 0 || after.where !== before.where) return { after };
  const sent = (await callsOf(page)).length;
  const same = now => now.keys.length === before.keys.length && now.keys.every(k => before.keys.includes(k));
  const close = { by: 'nichts zum Schließen', closed: false, escape: null };
  if (after.dialog) {
    await page.keyboard.press('Escape');
    await page.waitForTimeout(500);
    const now = await page.evaluate(look, area.frame);
    close.escape = !now.dialog;
    if (close.escape) Object.assign(close, { by: 'Escape', closed: true, same: same(now), focus: now.focus });
  }
  if (!close.closed) {
    const closer = (await page.evaluate(look, area.frame)).keys.find(k => opened.includes(k) && CLOSER.test(k.split('|')[1]));
    if (closer) {
      await byKey(page, closer).click();
      await page.waitForTimeout(SETTLE);
      const now = await page.evaluate(look, area.frame);
      Object.assign(close, { by: `„${closer.split('|')[1]}“`, closed: !now.keys.includes(closer) || same(now), same: same(now), focus: now.focus });
    }
  }
  close.sent = (await callsOf(page)).slice(sent).filter(c => !isRead(c.m)).map(c => `${c.api}.${c.m}`);
  // A control inside a window that closed with it cannot take the focus back
  // (a related term in the glossary): then any control of the page will do,
  // only "nowhere" is a note.
  const left = (await page.evaluate(look, area.frame)).keys;
  close.focusBack = close.focus === last || (!left.includes(last) && String(close.focus).includes('|'));
  return { after, close };
};

const refused = area => async (page, el) => {
  await page.evaluate(() => { window.__refuse = true; });
  const box = await el.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await page.waitForTimeout(SETTLE + 300);
  return { after: await page.evaluate(look, area.frame) };
};

// ── the areas ────────────────────────────────────────────────────────────
async function inventory() {
  const { context, page } = await fresh();
  const list = [];
  const first = t => t.split('\n')[0].trim();
  // On a phone the labels of the bar are hidden: read the text, not what shows.
  const items = await page.locator('.sidebar-item').evaluateAll(all => all.map(e => (e.querySelector('.sidebar-item__label')?.textContent ?? e.textContent ?? '').trim()));
  // the area "Enterprise" is the one whose row of tabs appears
  let ent = -1;
  for (const [i, t] of items.entries()) {
    await reach(page, { steps: [{ sel: '.sidebar-item', nth: i }] });
    if (await page.locator('.ent-tabs').count()) { ent = i; continue; }
    list.push({ name: t, steps: [{ sel: '.sidebar-item', nth: i }] });
  }
  if (ent >= 0) {
    await reach(page, { steps: [{ sel: '.sidebar-item', nth: ent }] });
    const groups = await page.locator('.ent-groups button').count();
    for (let g = 0; g < Math.max(groups, 1); g++) {
      if (groups) { await page.locator('.ent-groups button').nth(g).click(); await page.waitForTimeout(400); }
      const group = groups ? first(await page.locator('.ent-groups button').nth(g).innerText()) : '';
      const tabs = (await page.locator('.ent-tabs [role=tab]').allInnerTexts()).map(first);
      tabs.forEach((t, k) => list.push({
        name: `${items[ent]} › ${group ? `${group} › ` : ''}${t}`,
        steps: [{ sel: '.sidebar-item', nth: ent }, ...(groups ? [{ sel: '.ent-groups button', nth: g }] : []), { sel: '.ent-tabs [role=tab]', nth: k }],
      }));
    }
  }
  await context.close();
  if (list.length) list[0].frame = true;
  return list;
}

const label = key => key.split('|')[1] || key.split('|')[0];
const pathText = path => path.map(label).join(' › ');
const tally = calls => {
  const c = new Map();
  for (const x of calls) if (!isRead(x.m)) c.set(`${x.api}.${x.m}(${x.a})`, (c.get(`${x.api}.${x.m}(${x.a})`) ?? 0) + 1);
  return c;
};
const kinds = calls => [...new Set(calls.filter(x => !isRead(x.m)).map(x => `${x.api}.${x.m}`))].sort().join(', ');

let stop = false;
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => {
  if (stop) process.exit(130);
  stop = true;
  console.error('\nUnterbrochen: der laufende Bereich bleibt offen, fertige Bereiche stehen im Zwischenstand.');
});

async function runArea(area) {
  const out = { name: area.name, status: 'offen', controls: 0, inputs: 0, dialogs: [], findings: [], notes: [], open: [], lastAction: '' };
  const queue = [];
  let active = 0;
  const began = Date.now();
  const done = action => {
    out.inputs++;
    out.lastAction = action;
    if (out.inputs % 25 === 0) console.error(`  ${area.name}: ${out.inputs} Eingaben, ${queue.length} Knöpfe warten, ${Math.round((Date.now() - began) / 1000)} s`);
  };
  // what opens is often the same form in every row: one kind is tapped once per area
  const known = new Set();

  const one = (path, key, depth) => queue.push(async () => {
    const where = pathText([...path, key]);
    if (out.inputs >= BUDGET) { out.open.push({ path: where, what: `nicht getippt: mehr als ${BUDGET} Eingaben in diesem Bereich (--budget)` }); return; }
    const once = await trial(area, path, key, tap(area, false));
    done(`${where}: ein Tipp`);
    if (once.lost || once.error) { out.open.push({ path: where, what: once.lost ? `nicht mehr gefunden (${label(once.lost)})` : `Tipp scheiterte: ${once.error}` }); return; }
    if (once.errors.length) out.findings.push({ path: where, what: `Fehler der Seite nach einem Tipp: ${once.errors[0]}` });
    // a tap that leads to another area opens nothing here: that area has its own run
    const jump = once.after.where !== once.where;
    if (jump) out.notes.push({ path: where, what: `führt in einen anderen Bereich: ${once.after.where}` });
    const opened = jump ? [] : once.after.keys.filter(k => !once.before.includes(k));
    const wrote = tally(once.calls);
    if (once.calls.length === 0 && opened.length === 0 && !jump) return;

    const twice = await trial(area, path, key, tap(area, true));
    done(`${where}: zwei Tipps`);
    if (twice.lost || twice.error) out.open.push({ path: where, what: `Doppeltipp nicht prüfbar: ${twice.lost ? 'nicht mehr gefunden' : twice.error}` });
    else {
      if (twice.errors.length) out.findings.push({ path: where, what: `Fehler der Seite nach zwei Tipps: ${twice.errors[0]}` });
      for (const [call, n] of tally(twice.calls)) {
        const single = wrote.get(call) ?? 0;
        if (n > single && single > 0) out.findings.push({ path: where, what: `Doppeltipp sendet ${call.slice(0, 110)} ${n}-mal statt ${single}-mal` });
        else if (n > single) out.notes.push({ path: where, what: `der zweite Tipp traf etwas Neues und sendete ${call.slice(0, 110)}` });
      }
    }

    const typed = await trial(area, path, key, keys(area, key));
    done(`${where}: Tastatur${opened.length ? ' und Schließen' : ''}`);
    if (typed.lost || typed.error) out.open.push({ path: where, what: `Tastatur nicht prüfbar: ${typed.lost ? 'nicht mehr gefunden' : typed.error}` });
    else {
      if (typed.errors.length) out.findings.push({ path: where, what: `Fehler der Seite nach der Tastatur: ${typed.errors[0]}` });
      const k = kinds(typed.calls.filter(c => !typed.close?.sent.includes(`${c.api}.${c.m}`)));
      const jumped = typed.after.where !== typed.where;
      const openedByKey = !jumped && typed.after.keys.filter(x => !typed.before.includes(x)).length > 0;
      if (k !== kinds(once.calls) || openedByKey !== opened.length > 0 || jumped !== jump) {
        out.findings.push({ path: where, what: `Tastatur wirkt anders als der Tipp (Tipp: ${kinds(once.calls) || 'kein Auftrag'}${opened.length ? ', öffnet etwas' : ''}; Tastatur: ${k || 'kein Auftrag'}${openedByKey ? ', öffnet etwas' : ''})` });
      }
      if (opened.length && typed.close) {
        const c = typed.close;
        const kind = once.after.dialog ? 'Dialog' : 'Aufklappbereich';
        const result = [];
        if (c.sent.length) { result.push(`Schließen sendet ${c.sent.join(', ')}`); out.findings.push({ path: where, what: `Schließen mit ${c.by} sendet einen Auftrag: ${c.sent.join(', ')}` }); }
        if (once.after.dialog && !once.after.focusInDialog) { result.push('Fokus nicht im Dialog'); out.notes.push({ path: where, what: 'nach dem Öffnen liegt der Tastaturfokus nicht im Dialog' }); }
        if (once.after.dialog && c.escape === false) { result.push('Escape schließt nicht'); out.notes.push({ path: where, what: 'Escape schließt den Dialog nicht' }); }
        if (c.closed && !c.focusBack && once.after.dialog) { result.push('Fokus danach nicht am Auslöser'); out.notes.push({ path: where, what: `nach dem Schließen liegt der Fokus nicht wieder auf dem Auslöser (sondern: ${c.focus})` }); }
        if (!c.closed && c.by !== 'nichts zum Schließen') { result.push('blieb offen'); out.open.push({ path: where, what: `ließ sich mit ${c.by} nicht schließen` }); }
        out.dialogs.push({ path: where, title: once.after.title, kind, close: c.closed ? `geschlossen mit ${c.by}` : c.by, result: result.join(', ') || 'ohne Befund', controls: opened.length });
      }
    }

    if (wrote.size > 0) {
      const no = await trial(area, path, key, refused(area));
      done(`${where}: Auftrag abgelehnt`);
      if (no.lost || no.error) out.open.push({ path: where, what: `Fehlerzustand nicht prüfbar: ${no.lost ? 'nicht mehr gefunden' : no.error}` });
      else {
        if (no.errors.length) out.findings.push({ path: where, what: `Fehler der Seite, wenn der Auftrag abgelehnt wird: ${no.errors[0]}` });
        const fresh_ = no.after.said.filter(s => !once.after.said.includes(s));
        if (no.calls.some(c => c.refused) && fresh_.length === 0) out.notes.push({ path: where, what: 'abgelehnter Auftrag: keine Meldung in einem Hinweisfeld gefunden (von Hand ansehen)' });
      }
    }

    if (depth + 1 < MOST.length) {
      const news = opened.filter(k => !known.has(label(k)));
      for (const k of news) known.add(label(k));
      for (const k of pick(news, MOST[depth + 1], [...path, key])) one([...path, key], k, depth + 1);
    }
  });

  /** At most `most`, and of controls with the same name the first two; the rest is written down. */
  const pick = (all, most, path) => {
    const take = [];
    const kindsLeft = new Map();
    for (const k of all) {
      if (Number(k.split('|').pop()) >= 2) { kindsLeft.set(label(k), (kindsLeft.get(label(k)) ?? 0) + 1); continue; }
      if (take.length >= most) { out.open.push({ path: pathText([...path, k]), what: `nicht getippt: mehr als ${most} Knöpfe auf dieser Ebene` }); continue; }
      take.push(k);
    }
    for (const [name, n] of kindsLeft) out.notes.push({ path: pathText(path) || '(Bereich)', what: `„${name}“: ${n} weitere gleichnamige nicht einzeln getippt (zwei davon geprüft)` });
    return take;
  };

  const { context, page } = await fresh();
  try {
    await reach(page, area);
    const all = (await page.evaluate(look, area.frame)).keys;
    out.controls = all.length;
    for (const k of pick(all, MOST[0], [])) one([], k, 0);
  } finally {
    await context.close();
  }
  await new Promise(resolve => {
    const next = () => {
      if (stop) queue.length = 0;
      if (queue.length === 0 && active === 0) return resolve();
      while (active < WORKERS && queue.length) {
        active++;
        queue.shift()().catch(e => out.open.push({ path: '(Lauf)', what: String(e.message).slice(0, 160) })).finally(() => { active--; next(); });
      }
    };
    next();
  });
  if (stop) return null;
  out.status = 'fertig';
  out.result = out.findings.length ? 'Befunde' : out.open.length ? 'offene Fälle' : 'ohne Befund';
  return out;
}

const state = readState();
let code = 0;
try {
  const areas = await inventory();
  state.order = areas.map(a => a.name);
  const wanted = areas.filter(a => !AREA || a.name.toLowerCase().includes(AREA.toLowerCase()));
  const skip = wanted.filter(a => state.areas[a.name]?.status === 'fertig' && !AREA);
  console.error(`${areas.length} Bereiche; ${skip.length} schon fertig für diesen Stand, ${wanted.length - skip.length} zu prüfen. Zwischenstand: ${STATE}`);
  writeState(state);
  for (const area of wanted) {
    if (stop) break;
    if (skip.includes(area)) continue;
    const began = Date.now();
    const result = await runArea(area);
    if (result === null) break;
    state.areas[area.name] = result;
    writeState(state);
    console.error(`fertig: ${area.name} (${result.controls} Knöpfe, ${result.inputs} Eingaben, ${result.dialogs.length} Dialoge, ${result.findings.length} Befunde, ${result.open.length} offen, ${Math.round((Date.now() - began) / 1000)} s)`);
  }
  const left = state.order.filter(n => state.areas[n]?.status !== 'fertig');
  const tapped = state.order.map(n => state.areas[n]).filter(a => a?.status === 'fertig');
  console.error(left.length ? `Noch nicht getippt: ${left.join(', ')}` : 'Alle Bereiche sind durchgetippt.');
  console.error(verdict(tapped));
  if (tapped.some(a => a.findings.length + a.open.length > 0)) code = 1;
  if (stop) code = 130;
} finally {
  await browser.close();
  await server.close();
}
process.exit(code);
