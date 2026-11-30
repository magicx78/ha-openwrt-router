// IoT OWL brand layer of the panel (owl-brand 1.0.0): rules that can break
// silently (node:test, no dependencies).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SURFACES, THEME_CSS, TOKENS_CSS, VARS, contrast, raw, rgba } from './brandColors.mjs';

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
  assert.match(THEME_CSS, /\.diag-btn--primary \{[^}]*background: var\(--acid\);[^}]*color: var\(--on-acid\);/);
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

test('every CSS variable the panel reads is defined (theme, tokens, or set by the panel itself)', () => {
  const defined = new Set(VARS.keys());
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
  assert.match(read(join(BRAND, 'VERSION')), /^owl-brand 1\.0\.0\n/);
  assert.match(TOKENS_CSS, /IoT OWL – Design-Tokens v1\.0\.0/);
});

test('the tokens are moved from :root (no match in a shadow root) to .owl-scope', () => {
  assert.equal(TOKENS_CSS.split(':root {').length, 2, 'exactly one :root block');
  assert.match(owlBrandTs, /tokensCss\.replace\(':root \{', `\.\$\{OWL_SCOPE_CLASS\} \{`\)/);
  assert.match(owlBrandTs, /OWL_SCOPE_CLASS = 'owl-scope'/);
  // the panel element (HA) and the dev container carry the class; brand CSS before the panel's
  assert.match(mainTsx, /this\.classList\.add\(OWL_SCOPE_CLASS\);/);
  assert.match(mainTsx, /devContainer\.className = OWL_SCOPE_CLASS;/);
  assert.match(mainTsx, /const PANEL_CSS = `\$\{brandCss\(\)\}\\n\$\{topologyCSS\}`;/);
  assert.equal((mainTsx.match(/textContent = PANEL_CSS;/g) ?? []).length, 2);
  assert.equal((mainTsx.match(/installBrandFonts\(\);/g) ?? []).length, 2);
});

const FONT_FILES = [...owlBrandTs.matchAll(/'([\w-]+\.woff2)'/g)].map(m => m[1]);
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
  // fonts.css as raw text: with ?inline Vite rewrites url(./x) of files it finds
  // (dev: /@fs paths, build: emitted or base64-inlined fonts) and the filter on
  // url(./file) matched nothing – no font was loaded (found in the browser check)
  assert.match(owlBrandTs, /import fontsCss from '\.\.\/\.\.\/\.\.\/owl-brand\/fonts\/fonts\.css\?raw';/);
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
