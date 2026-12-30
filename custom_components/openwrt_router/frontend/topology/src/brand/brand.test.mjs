// IoT OWL brand layer of the panel (owl-brand 1.0.0): rules that can break
// silently (node:test, no dependencies).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SURFACES, THEME_CSS, TOKENS_CSS, VARS, contrast, raw, rgba } from './brandColors.mjs';
import { PANEL_CSS_FILES, parseColour, rules, textColours } from './textContrast.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const SRC = join(here, '..');
const BRAND = join(here, '../../../owl-brand');
const owlBrandTs = readFileSync(join(here, 'owlBrand.ts'), 'utf8');
const mainTsx = readFileSync(join(SRC, 'main.tsx'), 'utf8');

const walk = dir => readdirSync(dir).flatMap(n => {
  const p = join(dir, n);
  return statSync(p).isDirectory() ? walk(p) : [p];
});
const FILES = walk(SRC);
const read = p => readFileSync(p, 'utf8');
const noComments = s => s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');

// ── Status colours ─────────────────────────────────────────────────────────
const STATUS = { ok: '--green', warning: '--amber', error: '--red', info: '--blue', unknown: '--slate' };

test('status colours follow the brand: OK acid, info teal, warning warn, error pink', () => {
  assert.equal(raw('--green'), raw('--acid'));
  assert.equal(raw('--blue'), raw('--teal'));
  assert.equal(raw('--amber'), raw('--warn'));
  assert.equal(raw('--red'), raw('--pink'));
  assert.equal(raw('--success'), raw('--acid'));
  assert.equal(raw('--warning'), raw('--warn'));
  assert.equal(raw('--danger'), raw('--pink'));
});

test('every status has its own colour, and "unknown" never looks like OK', () => {
  const vals = Object.entries(STATUS).map(([k, v]) => [k, rgba(v)]);
  for (let i = 0; i < vals.length; i++) {
    for (let j = i + 1; j < vals.length; j++) {
      const [a, ca] = vals[i];
      const [b, cb] = vals[j];
      const dist = Math.hypot(...[0, 1, 2].map(k => ca[k] - cb[k]));
      assert.ok(dist >= 100, `${a} and ${b} too close (${dist.toFixed(0)})`);
    }
  }
  // unknown is the neutral brand grey: low saturation, much darker than acid
  const [r, g, b] = rgba('--slate');
  assert.ok(Math.max(r, g, b) - Math.min(r, g, b) < 50, 'unknown is neutral');
  assert.ok(contrast('--green', '--bg') / contrast('--slate', '--bg') > 3);
  assert.notEqual(raw('--rgb-unknown'), raw('--rgb-acid'));
  // the internet node and the Self-Healing tab use it
  const topo = read(join(SRC, 'topology.css'));
  assert.match(topo, /\.inet-unknown \{ --inet-rgb: var\(--rgb-unknown\); \}/);
});

test('the step between warning and error stays its own colour (panel addition)', () => {
  for (const v of ['--amber', '--red', '--green']) assert.notEqual(raw('--x-high'), raw(v));
  assert.match(THEME_CSS, /NOT in owl-brand 1\.0\.0/);
});

// ── Contrast (brand rule 6) ────────────────────────────────────────────────
test('every text colour is at least 4.5:1 on every panel surface', () => {
  const texts = ['--text-primary', '--text-secondary', '--text-muted', '--text-strong',
    '--green', '--amber', '--red', '--blue', '--x-high', '--acid', '--teal', '--warn', '--pink'];
  for (const fg of texts) {
    for (const bg of SURFACES) {
      const c = contrast(fg, bg);
      assert.ok(c >= 4.5, `${fg} on ${bg}: ${c.toFixed(2)}`);
    }
  }
});

test('status text on its own tinted background stays at least 4.5:1', () => {
  for (const [fg, bg] of [['--green', '--green-dim'], ['--amber', '--amber-dim'], ['--red', '--red-dim'], ['--blue', '--blue-dim']]) {
    const base = rgba('--surface');
    // tint over the card colour, text over the tint
    const tint = rgba(bg);
    const tinted = [0, 1, 2].map(i => tint[i] * tint[3] + base[i] * (1 - tint[3]));
    const fgc = rgba(fg);
    const lin = c => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
    const [x, y] = [lum(fgc), lum(tinted)].sort((p, q) => q - p);
    assert.ok((x + 0.05) / (y + 0.05) >= 4.5, `${fg} on ${bg}`);
  }
});

test('black text on acid, teal, warn and pink fills (README: never white on pink)', () => {
  assert.equal(raw('--on-acid'), '#000000');
  assert.equal(raw('--on-pink'), '#000000');
  // the main button is drawn by its ::before in --fill (controls.css)
  const controls = read(join(here, 'controls.css'));
  assert.match(controls, /\.diag-btn--primary,[^{]*\{\s*--fill: var\(--acid\);[^}]*color: var\(--on-acid\);/);
  assert.match(controls, /\.btn-go[^{]*::before \{[^}]*background: var\(--fill\);/);
  // "button" makes it win over the shared button rule, which counts as much as a class and an element
  assert.match(controls, /button:is\(\.btn-danger, \.cfg-btn--danger\) \{[^}]*color: var\(--pink\)/);
});

test('focus is always visible: acid, at least 3:1 on every surface', () => {
  assert.equal(raw('--border-focus'), raw('--acid'));
  for (const bg of SURFACES) assert.ok(contrast('--border-focus', bg) >= 3, bg);
});

// ── One place for colours ──────────────────────────────────────────────────
const COLOUR_LITERAL = /#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(\s*\d/;

test('no hard-coded colour outside the token file and the theme layer', () => {
  const allowed = new Set([join(here, 'owl-theme.css')]);
  const offenders = [];
  for (const f of FILES) {
    if (allowed.has(f)) continue;
    const isCss = f.endsWith('.css');
    const isCode = /\.tsx?$/.test(f) && !/(Mock|mockData)\.ts$/.test(f) && !f.endsWith('.d.ts');
    if (!isCss && !isCode) continue;
    noComments(read(f)).split('\n').forEach((line, i) => {
      if (COLOUR_LITERAL.test(line)) offenders.push(`${relative(SRC, f)}:${i + 1}: ${line.trim()}`);
    });
  }
  assert.deepEqual(offenders, []);
});

// Set by Home Assistant itself (main.globals.ts, since 2025.6) and read with a
// 0 px fallback: the device safe areas the panel container is padded by.
// The theme colours below are for the dashboard cards (src/cards): they follow
// the user's Home Assistant theme, which always defines them.
const HOST_VARS = [
  '--safe-area-inset-top', '--safe-area-inset-bottom',
  '--primary-text-color', '--secondary-text-color', '--divider-color', '--secondary-background-color',
  '--primary-color', '--success-color', '--warning-color', '--error-color',
];

test('every CSS variable the panel reads is defined (theme, tokens, or set by the panel itself)', () => {
  const defined = new Set([...VARS.keys(), ...HOST_VARS]);
  const used = new Map();
  for (const f of FILES) {
    if (!/\.(css|tsx?)$/.test(f) || f.endsWith('.test.mjs')) continue;
    const src = noComments(read(f));
    for (const m of src.matchAll(/(?:^|[\s{;'"(])(--[\w-]+)\s*['"]?\s*:/g)) defined.add(m[1]);
    for (const m of src.matchAll(/var\((--[\w-]+)/g)) used.set(m[1], relative(SRC, f));
    for (const m of src.matchAll(/getPropertyValue\('(--[\w-]+)'\)|v\('(--[\w-]+)'\)/g)) used.set(m[1] ?? m[2], relative(SRC, f));
  }
  const missing = [...used].filter(([v]) => !defined.has(v)).map(([v, f]) => `${v} (${f})`);
  assert.deepEqual(missing, []);
});

// ── Tokens and fonts from the brand template ──────────────────────────────
test('the brand copy is unchanged (SHA256SUMS) and carries its version', () => {
  const sums = read(join(BRAND, 'SHA256SUMS')).trim().split('\n');
  const listed = sums.map(l => l.split(/\s+/)[1]).sort();
  const onDisk = walk(BRAND).map(p => relative(BRAND, p)).filter(p => !['SHA256SUMS', 'VERSION'].includes(p)).sort();
  assert.deepEqual(listed, onDisk);
  for (const line of sums) {
    const [hash, file] = line.split(/\s+/);
    assert.equal(createHash('sha256').update(readFileSync(join(BRAND, file))).digest('hex'), hash, file);
  }
  // VERSION names only the template, its repository and commit (no address, no host)
  assert.equal(read(join(BRAND, 'VERSION')), 'owl-brand 1.0.0\nrepo: magicx78/owl-brand\ncommit: 4680adf\n');
  assert.match(TOKENS_CSS, /IoT OWL – Design-Tokens v1\.0\.0/);
});

test('the tokens are moved from :root (no match in a shadow root) to .owl-scope', () => {
  assert.equal(TOKENS_CSS.split(':root {').length, 2, 'exactly one :root block');
  // at build time (vite.config.ts → virtual:owl-tokens), by a pattern (minified CSS has ":root{"),
  // failing the build when nothing moved; run on real input in brandRuntime.test.mjs
  const scopeTs = read(join(here, 'scopeTokens.ts'));
  assert.match(scopeTs, /css\.replace\(\/:root\\s\*\\\{\/g,/);
  assert.match(scopeTs, /throw new Error\('owl-brand: the token block on :root was not found/);
  assert.match(scopeTs, /export const OWL_SCOPE_CLASS = 'owl-scope';/);
  assert.match(owlBrandTs, /import tokensCss from 'virtual:owl-tokens';/);
  // at run time an unscoped bundle only logs (a throw would leave HA without the panel; panelMount.test.mjs)
  assert.match(owlBrandTs, /export function brandCss\(tokens: string = tokensCss\): string \{\n\s*if \(!tokens\.startsWith\(`\.\$\{OWL_SCOPE_CLASS\} \{`\)\) \{\n\s*console\.error\(/);
  assert.doesNotMatch(noComments(owlBrandTs), /throw /);
  assert.match(owlBrandTs, /return `\$\{tokens\}\\n\$\{themeCss\}`;/);
  // the panel element (HA) and the dev container carry the class; brand CSS before the panel's
  assert.match(mainTsx, /this\.classList\.add\(OWL_SCOPE_CLASS\);/);
  assert.match(mainTsx, /devContainer\.className = OWL_SCOPE_CLASS;/);
  assert.match(mainTsx, /const PANEL_CSS = `\$\{brandCss\(\)\}\\n\$\{topologyCSS\}\\n\$\{simpleCSS\}\\n\$\{glossaryCSS\}\\n\$\{internetLogCSS\}\\n\$\{weeklyCSS\}\\n\$\{usageCSS\}\\n\$\{healingCSS\}\\n\$\{tuneCSS\}\\n\$\{recordsCSS\}\\n\$\{vpnCSS\}\\n\$\{openingsCSS\}\\n\$\{assistCSS\}\\n\$\{firewallCSS\}\\n\$\{remoteCSS\}\\n\$\{backupsCSS\}\\n\$\{linksCSS\}\\n\$\{choiceCSS\}\\n\$\{troubleCSS\}\\n\$\{placementCSS\}\\n\$\{helpCSS\}\\n\$\{nightCSS\}\\n\$\{sheetCSS\}\\n\$\{newcomersCSS\}\\n\$\{whatIfCSS\}\\n\$\{changesCSS\}\\n\$\{logCSS\}\\n\$\{vacationCSS\}\\n\$\{firmwareCSS\}\\n\$\{wifiPassCSS\}\\n\$\{dhcpCSS\}\\n\$\{replaceCSS\}\\n\$\{controlsCSS\}`;/);
  assert.equal((mainTsx.match(/textContent = PANEL_CSS;/g) ?? []).length, 2);
  assert.equal((mainTsx.match(/installBrandFonts\(\);/g) ?? []).length, 2);
});

const FONT_FILES = [...read(join(here, 'scopeTokens.ts')).matchAll(/'([\w-]+\.woff2)'/g)].map(m => m[1]);
const FONTS_CSS = read(join(BRAND, 'fonts/fonts.css'));
const usedBlocks = (FONTS_CSS.match(/@font-face\s*\{[^}]*\}/g) ?? []).filter(b => FONT_FILES.some(f => b.includes(`url(./${f})`)));

test('every font the panel references is shipped, and every shipped font is used', () => {
  const shipped = readdirSync(join(BRAND, 'fonts')).filter(f => f.endsWith('.woff2')).sort();
  assert.deepEqual([...FONT_FILES].sort(), shipped);
  // at least one @font-face block per file (the variable JetBrains Mono serves four weights)
  assert.deepEqual([...new Set(usedBlocks.map(b => /url\(\.\/([\w.-]+)\)/.exec(b)[1]))].sort(), [...FONT_FILES].sort());
  for (const b of usedBlocks) {
    const f = /url\(\.\/([\w.-]+)\)/.exec(b)[1];
    assert.ok(statSync(join(BRAND, 'fonts', f)).size > 1000, f);
    assert.match(b, /font-display: swap;/);
    assert.match(b, /unicode-range: U\+0000-00FF/, `${f}: the latin subset (German umlauts, ß)`);
  }
});

test('each brand family (heading, body, mono) has a shipped face', () => {
  const families = new Set(usedBlocks.map(b => /font-family: '([^']+)'/.exec(b)[1]));
  for (const [token, family] of [['--font-head', 'Syncopate'], ['--font-body', 'Barlow'], ['--font-mono', 'JetBrains Mono']]) {
    assert.ok(raw(token).startsWith(`'${family}'`), token);
    assert.ok(families.has(family), family);
  }
  assert.match(THEME_CSS, /\.view-title,\n\.owl-scope \.compare-view__title \{[^}]*font-family: var\(--font-head\);/);
  assert.match(THEME_CSS, /font-family: var\(--font-body\);/);
});

test('the licence of every shipped font lies next to it', () => {
  const fonts = readdirSync(join(BRAND, 'fonts'));
  for (const [prefix, licence] of [['barlow-', 'OFL-Barlow.txt'], ['jetbrains-mono-', 'OFL-JetBrainsMono.txt'], ['syncopate-', 'LICENSE-Syncopate-Apache-2.0.txt']]) {
    if (fonts.some(f => f.startsWith(prefix))) assert.ok(fonts.includes(licence), licence);
  }
  assert.match(read(join(BRAND, 'fonts/OFL-Barlow.txt')), /SIL OPEN FONT LICENSE/i);
  assert.match(read(join(BRAND, 'fonts/OFL-JetBrainsMono.txt')), /SIL OPEN FONT LICENSE/i);
  assert.match(read(join(BRAND, 'fonts/LICENSE-Syncopate-Apache-2.0.txt')), /Apache License/);
});

test('no request leaves Home Assistant: fonts come from the integration, no CDN', () => {
  for (const b of usedBlocks) assert.doesNotMatch(b, /https?:/);
  assert.doesNotMatch(noComments(owlBrandTs), /https?:\/\//);
  assert.doesNotMatch(noComments(THEME_CSS), /url\(|@import|https?:/);
  for (const f of FILES.filter(p => p.endsWith('.css'))) assert.doesNotMatch(noComments(read(f)), /@import|fonts\.googleapis|fonts\.gstatic/, f);
  // production: relative to the bundle (frontend/dist → frontend/owl-brand/fonts)
  assert.match(owlBrandTs, /const rel = '\.\.\/owl-brand\/fonts\/';\n\s*return new URL\(rel, import\.meta\.url\)\.href;/);
  // @font-face once in document.head (Chrome ignores it inside a shadow root)
  assert.match(owlBrandTs, /if \(doc\.getElementById\(FONT_STYLE_ID\)\) return;/);
  assert.match(owlBrandTs, /doc\.head\.appendChild\(style\);/);
  // fonts.css through the virtual module (comments stripped, url(./x) kept): with
  // ?inline Vite rewrites url(./x) of files it finds (dev: /@fs paths, build:
  // emitted or base64-inlined fonts) and no font was loaded (browser check)
  assert.match(owlBrandTs, /import fontsCss from 'virtual:owl-font-faces';/);
  const viteConfig = read(join(here, '../../vite.config.ts'));
  assert.match(viteConfig, /'virtual:owl-tokens': async \(\) => tokensModuleSource\(await readFile\(join\(BRAND_DIR, 'tokens', 'owl-tokens\.css'\), 'utf8'\)\),/);
  assert.match(viteConfig, /'virtual:owl-font-faces': async \(\) => fontFacesModuleSource\(await readFile\(join\(BRAND_DIR, 'fonts', 'fonts\.css'\), 'utf8'\)\),/);
  assert.match(viteConfig, /plugins: \[.*react\(\), owlBrandDev\(\), owlBrandModules\(\)\]/);
  // the dev route survives a malformed escape
  assert.match(viteConfig, /try \{\n\s*rel = decodeURIComponent\(/);
  for (const f of FONT_FILES) assert.ok(FONTS_CSS.includes(`url(./${f})`), f);
});

// ── Motion (brand rule 2) and dark only (rule 5) ──────────────────────────
test('prefers-reduced-motion switches every animation and transition off', () => {
  assert.match(THEME_CSS, /@media \(prefers-reduced-motion: reduce\) \{\n\s*\.owl-scope \*, \.owl-scope \*::before, \.owl-scope \*::after \{\n\s*animation: none !important;\n\s*transition: none !important;/);
});

test('only dark, like the brand: dark native controls', () => {
  assert.match(TOKENS_CSS, /color-scheme: dark;/);
  assert.match(THEME_CSS, /\.owl-scope \{\n\s*color-scheme: dark;/);
});

// ── Review of PR #94: rules that a single wrong edit would break ──────────
const CSS_RULES = PANEL_CSS_FILES.flatMap(f => rules(read(f)).map(r => ({ ...r, file: relative(SRC, f) })));
const PANEL_CODE = FILES.filter(f => /\.tsx?$/.test(f) && !/(Mock|mockData)\.ts$/.test(f) && !f.endsWith('.d.ts'));
const NAMED = ['red', 'white', 'black', 'blue', 'green', 'yellow', 'orange', 'purple', 'gray', 'grey', 'pink', 'cyan',
  'magenta', 'lime', 'navy', 'teal', 'silver', 'gold', 'violet', 'brown', 'maroon', 'olive', 'aqua', 'fuchsia',
  'crimson', 'coral', 'salmon', 'tomato', 'indigo', 'orchid', 'plum', 'khaki', 'tan', 'beige', 'ivory', 'turquoise',
  'skyblue', 'royalblue', 'darkred', 'darkgreen', 'lightgray', 'lightgrey', 'darkgray', 'darkgrey', 'whitesmoke'];
const COLOUR_PROPS = /^(color|background(-color)?|border(-(top|right|bottom|left))?(-color)?|outline(-color)?|fill|stroke|box-shadow|text-shadow|caret-color|accent-color|text-decoration(-color)?)$/;

// The printed emergency sheet is paper: black on white, whatever the panel looks like.
const PAPER = ['emergency/paper.css', 'emergency/page.css'];

test('no named colour (red, white, …) in a stylesheet or a style object', () => {
  const offenders = [];
  const named = new RegExp(`(?<![-\\w(])(${NAMED.join('|')})(?![-\\w(])`, 'i');
  for (const { selector, body, file } of CSS_RULES) {
    if (PAPER.includes(file)) continue;
    for (const m of body.matchAll(/([\w-]+)\s*:\s*([^;]+)/g)) {
      if (!COLOUR_PROPS.test(m[1])) continue;
      const value = m[2].replace(/var\([^)]*\)/g, '');
      if (named.test(value)) offenders.push(`${file}: ${selector} { ${m[1]}: ${m[2].trim()} }`);
    }
  }
  for (const f of PANEL_CODE) {
    for (const m of noComments(read(f)).matchAll(/\b(color|background|fill|stroke|borderColor)\s*[:=]\s*['"]([a-z]+)['"]/gi)) {
      if (NAMED.includes(m[2].toLowerCase())) offenders.push(`${relative(SRC, f)}: ${m[0]}`);
    }
  }
  assert.deepEqual(offenders, []);
});

test('no :root rule anywhere in the panel CSS (no match in the shadow root), the theme included', () => {
  for (const f of PANEL_CSS_FILES) assert.doesNotMatch(noComments(read(f)), /:root\b/, relative(SRC, f));
});

test('the brand scope is the panel element only: nothing styles <html> or <body> of Home Assistant', () => {
  for (const f of PANEL_CODE) {
    const src = noComments(read(f));
    assert.doesNotMatch(src, /document\.documentElement|document\.body\.(classList|style|className)/, relative(SRC, f));
  }
  for (const f of PANEL_CSS_FILES) {
    // page.css goes into the document while the sheet is printed: nothing outside "@media print"
    const css = relative(SRC, f) === 'emergency/page.css' ? noComments(read(f)).replace(/@media print \{[\s\S]*\n\}/, '') : noComments(read(f));
    assert.doesNotMatch(css, /(^|[\s,}])(html|body)\s*[{,.:[]/, relative(SRC, f));
  }
});

// text icons and status marks are graphics: 3:1 (WCAG 1.4.11); everything else is text: 4.5:1
const NON_TEXT = /(icon|-dot|__dot|swatch)\b/;
test('every text colour in the panel CSS is at least 4.5:1 on every surface (icons 3:1)', () => {
  const low = textColours()
    .filter(t => !/\bopacity:\s*0\s*;/.test(CSS_RULES.find(r => r.file === t.file && r.selector === t.selector)?.body ?? ''))
    .filter(t => t.contrast < (NON_TEXT.test(t.selector) ? 3 : 4.5))
    .map(t => `${t.file}: ${t.selector} ${t.value} ${t.contrast.toFixed(2)}`);
  assert.deepEqual(low, []);
  // the helper sees literal low-opacity text (the case it exists for)
  const fake = parseColour('rgba(var(--rgb-ink), 0.35)');
  assert.ok(fake && fake[3] === 0.35);
});

test('text on a solid status fill is black (README: never white on pink), at least 4.5:1', () => {
  const FILLS = ['--acid', '--teal', '--warn', '--pink', '--x-high', '--green', '--amber', '--red', '--blue', '--success', '--warning', '--danger', '--critical'];
  const offenders = [];
  for (const { selector, body, file } of CSS_RULES) {
    const bg = /(?:^|;|\s)background(?:-color)?\s*:\s*var\((--[\w-]+)\)\s*(?:!important)?\s*(?:;|$)/.exec(body);
    if (!bg || !FILLS.includes(bg[1])) continue;
    const fg = /(?:^|;|\s)color\s*:\s*var\((--[\w-]+)\)/.exec(body);
    if (!fg) continue;
    if (!['--on-acid', '--on-pink'].includes(fg[1])) offenders.push(`${file}: ${selector} ${bg[1]} / ${fg[1]}`);
    else assert.ok(contrast(fg[1], bg[1]) >= 4.5, selector);
  }
  assert.deepEqual(offenders, []);
  assert.ok(contrast('--text-strong', '--pink') < 4.5, 'white on pink would fail');
});

// status words in selectors and the colours they may never take
const OK_WORDS = /(?:^|[-_.\s"=[])(ok|good|excellent|online|success|healthy|low)(?=[\s"\].:,]|$)/;
const ERR_WORDS = /(?:^|[-_.\s"=[])(critical|error|offline|danger|failed|poor|down)(?=[\s"\].:,]|$)/;
const UNKNOWN_WORDS = /(?:^|[-_.\s"=[])(unknown|none|not_comparable)(?=[\s"\].:,]|$)/;
const usesAny = (body, names) => names.some(n => body.includes(`var(${n})`) || body.includes(`--rgb-${n.slice(2)})`));
const OK_COLOURS = ['--acid', '--green', '--success', '--x-mint'];
const ERR_COLOURS = ['--pink', '--red', '--danger', '--critical'];

test('status classes keep their colour: OK never pink, errors never acid, unknown never OK', () => {
  const offenders = [];
  for (const { selector, body, file } of CSS_RULES) {
    for (const sel of selector.split(',').map(s => s.trim())) {
      const last = sel.split(/\s+/).pop();
      if (OK_WORDS.test(last) && usesAny(body, ERR_COLOURS)) offenders.push(`${file}: ${sel} (ok in error colour)`);
      if (ERR_WORDS.test(last) && usesAny(body, OK_COLOURS)) offenders.push(`${file}: ${sel} (error in ok colour)`);
      if (UNKNOWN_WORDS.test(last) && usesAny(body, OK_COLOURS)) offenders.push(`${file}: ${sel} (unknown in ok colour)`);
    }
  }
  assert.deepEqual(offenders, []);
  const topo = read(join(SRC, 'topology.css'));
  assert.match(topo, /\.health-badge--ok\s+\{ background: rgba\(var\(--rgb-acid\), 0\.18\);\s+color: var\(--success\); \}/);
});

test('components map "unknown" to the neutral colour, never to OK', () => {
  const offenders = [];
  for (const f of PANEL_CODE) {
    noComments(read(f)).split('\n').forEach((line, i) => {
      if (/unknown|unbekannt/i.test(line) && /var\(--(green|acid|success|x-mint)\)/.test(line)) offenders.push(`${relative(SRC, f)}:${i + 1}`);
    });
  }
  assert.deepEqual(offenders, []);
  // the DDNS row: OK green, error red, anything else slate (dot) and muted (text)
  const dp = noComments(read(join(SRC, 'components/DetailPanel.tsx')));
  const ddns = /function DdnsRow[\s\S]*?\n\}/.exec(dp)[0];
  assert.match(ddns, /const statusColor = svc\.status === 'ok'\n\s*\? 'var\(--green\)'\n\s*: svc\.status === 'error'\n\s*\? 'var\(--red\)'\n\s*: 'var\(--slate\)';/);
  assert.match(ddns, /const statusTextColor = svc\.status === 'ok' \|\| svc\.status === 'error' \? statusColor : 'var\(--text-muted\)';/);
  assert.match(ddns, /<span style=\{\{ color: statusTextColor \}\}>/);
  assert.ok(contrast('--slate', '--surface') < 4.5 && contrast('--text-muted', '--surface') >= 4.5, 'why slate is only the dot');
});

test('focus stays visible: the acid ring, no :focus-visible rule removes the outline', () => {
  assert.match(THEME_CSS, /\.owl-scope :focus-visible \{ outline-color: var\(--acid\); \}/);
  const offenders = [];
  for (const { selector, body, file } of CSS_RULES) {
    if (!/:focus-visible/.test(selector)) continue;
    if (selector === '.owl-scope button.row-open__btn:focus-visible') continue; // its ring runs around the whole row, checked below
    if (/outline(?:-style)?\s*:\s*(none|0)\b/.test(body) || /outline-width\s*:\s*0/.test(body)) offenders.push(`${file}: ${selector}`);
  }
  assert.deepEqual(offenders, []);
  assert.ok(CSS_RULES.some(r => /\.row-open__btn:focus-visible::after/.test(r.selector) && /outline: 2px solid var\(--acid\)/.test(r.body)), 'the ring of the row');
  // and no blanket outline reset that would also hide keyboard focus
  for (const { selector, body, file } of CSS_RULES) {
    if (/^(\*|button|a|input|select|:focus)$/.test(selector.trim())) assert.doesNotMatch(body, /outline\s*:\s*(none|0)/, `${file}: ${selector}`);
  }
});

// ── States that must not look the same (review of PR #94) ─────────────────
const dist = (a, b) => Math.hypot(...[0, 1, 2].map(k => a[k] - b[k]));
const ruleBody = sel => CSS_RULES.find(r => r.selector === sel)?.body ?? assert.fail(`no rule ${sel}`);

test('health: caution (warn) and warning (x-high) differ; heatmap: excellent (acid) and good (x-mint) differ', () => {
  assert.match(ruleBody('.health-badge--caution'), /color: var\(--warn\)/);
  assert.match(ruleBody('.health-badge--warning'), /color: var\(--x-high\)/);
  assert.match(ruleBody('.health-mode .node-card[data-health="warning"]'), /border-color: var\(--x-high\)/);
  assert.match(ruleBody('.node-card[data-heatmap="excellent"]'), /border-color: var\(--acid\)/);
  assert.match(ruleBody('.node-card[data-heatmap="good"]'), /border-color: var\(--x-mint\)/);
  assert.match(ruleBody('.heatmap-legend__row[data-heatmap="good"]      .heatmap-legend__swatch'), /background: var\(--x-mint\)/);
  assert.ok(dist(rgba('--warn'), rgba('--x-high')) >= 90);
  assert.ok(dist(rgba('--acid'), rgba('--x-mint')) >= 90);
});

test('wired (teal) and mesh links differ by colour, not only by dash pattern', () => {
  assert.ok(dist(rgba('--blue'), rgba('--cyan')) >= 100, `${raw('--blue')} vs ${raw('--cyan')}`);
  assert.match(ruleBody('.edge-wired-flow'), /stroke: var\(--blue\)/);
  assert.match(ruleBody('.edge-mesh-flow'), /stroke: var\(--cyan\)/);
  assert.match(ruleBody('.edge-highlighted .edge-mesh-flow'), /stroke: var\(--cyan\)/);
  assert.match(ruleBody('.edge-tooltip--mesh'), /--rgb-ink/);
  assert.match(ruleBody('.device-badge--mesh'), /color: var\(--cyan\)/);
});

test('pink means error only: categories, upload, bands, compare B and edge labels are not pink', () => {
  const pink = rgba('--pink');
  for (let i = 1; i <= 8; i++) assert.ok(dist(rgba(`--cat-${i}`), pink) >= 100, `--cat-${i}`);
  for (let i = 0; i <= 6; i++) assert.ok(dist(rgba(`--vlan-c${i}`), pink) >= 100, `--vlan-c${i}`);
  assert.ok(dist(rgba('--traffic-up-color'), pink) >= 100);
  assert.ok(dist(rgba('--traffic-up-color'), rgba('--traffic-down-color')) >= 100);
  // categories differ from each other
  for (let i = 1; i <= 8; i++) for (let j = i + 1; j <= 8; j++) assert.ok(dist(rgba(`--cat-${i}`), rgba(`--cat-${j}`)) >= 60, `--cat-${i} / --cat-${j}`);
  const pinkish = /var\(--(pink|red|danger|critical)\)|--rgb-pink/;
  for (const sel of ['.footer-traffic__up', '.ssid-badge--6g', '.compare-timeline__item.is-b', '.edge-label--ap']) assert.doesNotMatch(ruleBody(sel), pinkish, sel);
  const traffic = rules(read(join(SRC, 'enterprise/traffic/traffic.css')));
  for (const sel of ['.trf-chart__line--up', '.trf-chart__dot--up']) assert.doesNotMatch(traffic.find(r => r.selector === sel).body, pinkish, sel);
  const footer = read(join(SRC, 'components/GlobalFooter.tsx'));
  assert.match(footer, /\{ value: wifi5,\s+color: 'var\(--text-strong\)', label: '5 GHz' \}/);
  assert.doesNotMatch(footer, /var\(--pink\)/);
  // the roaming strip: AP colours (cycle of 8) never equal the disconnect marks (red)
  const stab = read(join(SRC, 'utils/stability.ts'));
  const ap = /const AP_COLORS = \[([^\]]*)\]/.exec(stab)[1].match(/--cat-\d/g);
  assert.equal(ap.length, 8);
  for (const c of ap) assert.ok(dist(rgba(c), rgba('--red')) >= 100, c);
});

test('chips: selected and unselected are clearly different (acid border and text vs faint border)', () => {
  for (const [file, sel] of [['enterprise/wifi/wifi.css', '.wifi-nav__btn'], ['enterprise/security/security.css', '.sec-nav__btn'], ['enterprise/diagnostics/diagnostics.css', '.dg-nav__btn']]) {
    const rs = rules(read(join(SRC, file)));
    const active = rs.find(r => r.selector === `${sel}.active`).body;
    assert.match(active, /color: var\(--acid\);/, sel);
    assert.match(active, /border-color: var\(--acid\);/, sel);
    assert.match(active, /background: var\(--green-dim\);/, sel);
  }
  const base = rules(read(join(SRC, 'enterprise/wifi/wifi.css'))).find(r => r.selector === '.wifi-nav__btn').body;
  assert.match(base, /border: 1px solid var\(--border-strong\);[^}]*color: var\(--text-secondary\);/);
  assert.ok(dist(rgba('--acid'), rgba('--text-secondary')) >= 100);
  assert.ok(rgba('--border-strong')[3] <= 0.25, 'unselected border is faint');
});

test('bold is 600: Barlow has no 700 face in owl-brand 1.0.0, no synthetic bold', () => {
  const offenders = [];
  for (const { selector, body, file } of CSS_RULES) {
    const w = /font-weight\s*:\s*(\d+|bold|bolder)/.exec(body);
    if (!w) continue;
    const heavy = w[1] === 'bold' || w[1] === 'bolder' || Number(w[1]) > 600;
    if (heavy && !/font-family:\s*var\(--font-(head|mono)\)/.test(body)) offenders.push(`${file}: ${selector} ${w[1]}`);
  }
  assert.deepEqual(offenders, []);
  assert.doesNotMatch(FONTS_CSS, /font-family: 'Barlow';\s*font-style: normal;\s*font-weight: 700;/, 'if owl-brand adds Barlow 700, ship it and drop this rule');
  assert.match(THEME_CSS, /\.owl-scope \{ font-synthesis: none; \}/);
  assert.match(THEME_CSS, /\.owl-scope :is\(b, strong, th, h1, h2, h3, h4, h5, h6\) \{ font-weight: 600; \}/);
  for (const f of PANEL_CODE) assert.doesNotMatch(noComments(read(f)), /fontWeight:\s*['"]?(700|800|900|bold)/, relative(SRC, f));
});

test('form controls use the brand font, without outranking any font rule of the panel', () => {
  // browsers give button/input/select/textarea their own font (Arial): the AP
  // card "Clients" buttons and the "Gruppe" dropdown showed it
  assert.match(THEME_CSS, /:where\(\.owl-scope\) :where\(button, input, select, textarea\) \{ font-family: inherit; \}/);
});

test('icons whose rule fades them stay at least 3:1 (the AP card chevron was 2.91:1)', () => {
  // textColours() counts opacity on the rule that sets the colour; a child that
  // only sets opacity fades its parent's colour, so check those by hand
  const topo = rules(read(join(SRC, 'topology.css')));
  const parent = topo.filter(r => /(^|,)\s*\.ap-card__clients\s*(,|$)/.test(r.selector) && /(^|[;\s])color\s*:/.test(r.body)).at(-1);
  assert.ok(parent, '.ap-card__clients colour');
  const colour = parseColour(/(?:^|[;\s])color\s*:\s*([^;]+)/.exec(parent.body)[1]);
  const chevron = topo.filter(r => r.selector === '.ap-card__clients-chevron').map(r => r.body).join(';');
  const opacity = Number(/opacity\s*:\s*([\d.]+)/.exec(chevron)?.[1] ?? 1);
  for (const s of SURFACES) {
    const bg = rgba(s).slice(0, 3);
    const fg = [colour[0], colour[1], colour[2], colour[3] * opacity];
    const mixed = fg.slice(0, 3).map((c, i) => c * fg[3] + bg[i] * (1 - fg[3]));
    const lum = ([r, g, b]) => { const l = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }; return 0.2126 * l(r) + 0.7152 * l(g) + 0.0722 * l(b); };
    const [a, b] = [lum(mixed), lum(bg)].sort((x, y) => y - x);
    assert.ok((a + 0.05) / (b + 0.05) >= 3, `chevron on ${s}: ${((a + 0.05) / (b + 0.05)).toFixed(2)}`);
  }
});

// ── One look for every card (docs/panel-look.md) ───────────────────────────
test('the shared controls come last, and no tab restyles them', () => {
  assert.match(read(join(SRC, 'main.tsx')), /\$\{controlsCSS\}`/);
  const shared = /\.(?:btn-go|btn-danger|big-switch|state-pill)\b/;
  const own = FILES.filter(f => f.endsWith('.css') && f !== join(here, 'controls.css') && shared.test(noComments(read(f))));
  assert.deepEqual(own.map(f => relative(SRC, f)), []);
});

test('a switch is always the shared one, with its state as a word', () => {
  const own = FILES.filter(f => f.endsWith('.tsx') && f !== join(here, 'Controls.tsx') && /role="switch"/.test(read(f)));
  assert.deepEqual(own.map(f => relative(SRC, f)), []);
  assert.match(read(join(here, 'Controls.tsx')), /'An'.*'Teils'.*'Aus'/);
});

test('every main button has the shared look: btn-go sits on a button of the panel', () => {
  const alone = FILES.filter(f => f.endsWith('.tsx')).flatMap(f =>
    [...read(f).matchAll(/className="([^"]*\bbtn-go\b[^"]*)"/g)]
      .filter(m => !/\b(?:simple-link|weekly-button|diag-btn|record-edit|ilog__btn|whatif-toggle|wall-text)\b/.test(m[1]))
      .filter(m => !(m[1] === 'btn-go' && read(f).includes('record-form__buttons')))
      .map(m => `${relative(SRC, f)}: ${m[1]}`));
  assert.deepEqual(alone, []);
});
