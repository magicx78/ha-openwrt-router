// The brand layer as it runs (node:test): owlBrand.ts bundled in memory with
// esbuild (Vite's own bundler, already in node_modules; nothing is written to
// disk), once like the dev server and once like `vite build` (minified CSS),
// and the committed bundle dist/topology-bundle.js itself.
//
// Review of PR #94: the first build minified the tokens to ":root{" and the
// scope replace looked for ":root {", so the shipped panel had no brand at all
// while every source test passed. These tests run the real code on the real
// (minified) input and read the built file.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build, transform } from 'esbuild';
import { THEME_CSS, TOKENS_CSS } from './brandColors.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const BRAND = join(here, '../../../owl-brand');
const DIST = join(here, '../../../dist/topology-bundle.js');
const BUNDLE_URL = 'https://ha.example/openwrt_router_topology/dist/topology-bundle.js?v=x';
const FONT_URL = 'https://ha.example/openwrt_router_topology/owl-brand/fonts/';

const toModule = code => import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

/** scopeTokens.ts on its own (vite.config.ts loads it the same way, without the app). */
async function loadScope() {
  const out = await build({ entryPoints: [join(here, 'scopeTokens.ts')], bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return toModule(out.outputFiles[0].text);
}

/** owlBrand.ts as an ES module with the virtual modules of vite.config.ts; `minify` treats ?inline CSS like `vite build`. */
async function loadOwlBrand(S, { dev, minify }) {
  const plugin = {
    name: 'owl-brand-test',
    setup(b) {
      b.onResolve({ filter: /\.css\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')), namespace: 'css-inline' }));
      b.onLoad({ filter: /.*/, namespace: 'css-inline' }, async a => {
        let css = readFileSync(a.path, 'utf8');
        if (minify) css = (await transform(css, { loader: 'css', minify: true })).code;
        return { contents: `export default ${JSON.stringify(css)};`, loader: 'js' };
      });
      // the same module sources as vite.config.ts (owlBrandModules)
      b.onResolve({ filter: /^virtual:owl-(tokens|font-faces)$/ }, a => ({ path: a.path, namespace: 'owl-virtual' }));
      b.onLoad({ filter: /.*/, namespace: 'owl-virtual' }, a => ({
        contents: a.path === 'virtual:owl-tokens'
          ? S.tokensModuleSource(readFileSync(join(BRAND, 'tokens/owl-tokens.css'), 'utf8'))
          : S.fontFacesModuleSource(readFileSync(join(BRAND, 'fonts/fonts.css'), 'utf8')),
        loader: 'js',
      }));
    },
  };
  const out = await build({
    entryPoints: [join(here, 'owlBrand.ts')],
    bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent',
    define: { 'import.meta.env.DEV': String(dev), 'import.meta.url': JSON.stringify(BUNDLE_URL) },
    plugins: [plugin],
  });
  return toModule(out.outputFiles[0].text);
}

/** A document stand-in: head and getElementById; documentElement must not be touched. */
function fakeDocument() {
  const byId = new Map();
  const head = [];
  return {
    head: { appendChild: el => { head.push(el); if (el.id) byId.set(el.id, el); } },
    getElementById: id => byId.get(id) ?? null,
    createElement: tag => ({ tagName: tag, id: '', textContent: '' }),
    get documentElement() { throw new Error('the brand must not touch <html> (it would restyle all of Home Assistant)'); },
    get body() { throw new Error('the brand must not touch <body>'); },
    headNodes: head,
  };
}

let S, DEV, PROD, MIN_TOKENS;
before(async () => {
  S = await loadScope();
  DEV = await loadOwlBrand(S, { dev: true, minify: false });
  PROD = await loadOwlBrand(S, { dev: false, minify: true });
  MIN_TOKENS = (await transform(TOKENS_CSS, { loader: 'css', minify: true })).code;
});

// ── Tokens on .owl-scope, also when minified ──────────────────────────────
test('the token file is moved to .owl-scope, formatted and minified (":root{" as vite emits CSS)', () => {
  assert.match(MIN_TOKENS, /^:root\{/, 'the minified form the first build missed');
  const scoped = S.scopeTokens(MIN_TOKENS);
  assert.match(scoped, /^\.owl-scope \{color-scheme:dark;--acid:\s*#aaff00;/);
  assert.doesNotMatch(scoped, /:root/);
  const dev = S.scopeTokens(TOKENS_CSS);
  assert.match(dev, /\.owl-scope \{\n\s*color-scheme: dark;/);
  assert.doesNotMatch(dev, /:root/);
  // the module vite.config.ts builds: no comments, starts with the scoped block
  const src = S.tokensModuleSource(TOKENS_CSS);
  assert.match(src, /^export default "\.owl-scope \{\\n  color-scheme: dark;\\n  --acid: #aaff00;/);
  assert.doesNotMatch(src, /:root|\/\*/);
});

test('scoping fails loudly instead of shipping unscoped tokens', () => {
  assert.throws(() => S.scopeTokens('.x{--acid:#aaff00}'), /token block on :root was not found/);
  assert.throws(() => S.scopeTokens(':root:not(.y){--acid:#aaff00}'), /token block on :root was not found/);
  assert.throws(() => S.scopeTokens(':root{--a:1}\n:root, html{--b:2}'), /token block on :root was not found/);
  // at build time this throw fails `vite build` (vite.config.ts uses tokensModuleSource)
  assert.throws(() => S.tokensModuleSource('/* no tokens */ .x{}'), /token block on :root was not found/);
  // the panel re-exports the same function
  assert.equal(PROD.scopeTokens(':root{--a:1}'), '.owl-scope {--a:1}');
});

test('brandCss() of the production build: tokens on .owl-scope, theme after them, no :root', () => {
  const css = PROD.brandCss();
  assert.match(css, /^\.owl-scope \{\n\s*color-scheme: dark;\n\s*--acid: #aaff00;/);
  assert.doesNotMatch(css.replace(/\/\*[\s\S]*?\*\//g, ''), /:root/);
  assert.ok(css.indexOf('--acid:') < css.indexOf('--rgb-acid'), 'tokens before the theme layer');
  for (const name of ['--rgb-acid', '--x-high', '--x-mint', '--x-lilac', '--text-muted', '--cyan']) assert.match(css, new RegExp(`${name}\\s*:`), name);
});

// ── Fonts: exact URLs, once, in document.head only ────────────────────────
test('font URLs: every shipped file under the integration path, nothing else, no comment text', () => {
  const css = PROD.fontFaceCss(FONT_URL);
  const urls = [...css.matchAll(/url\(([^)]*)\)/g)].map(m => m[1]);
  assert.equal(urls.length, 8, 'Barlow 400/500/600, Syncopate 700, JetBrains Mono 300/400/500/700');
  for (const u of urls) {
    assert.ok(u.startsWith(FONT_URL), u);
    assert.ok(PROD.OWL_FONT_FILES.includes(u.slice(FONT_URL.length)), u);
  }
  assert.deepEqual([...new Set(urls.map(u => u.slice(FONT_URL.length)))].sort(), [...PROD.OWL_FONT_FILES].sort());
  assert.doesNotMatch(css, /url\(\.\/|googleapis|gstatic|\/\*/);
});

test('production: fonts are looked up next to the bundle (frontend/owl-brand/fonts)', () => {
  const doc = fakeDocument();
  PROD.installBrandFonts(doc);
  const urls = [...doc.headNodes[0].textContent.matchAll(/url\(([^)]*)\)/g)].map(m => m[1]);
  assert.ok(urls.length > 0);
  for (const u of urls) assert.ok(u.startsWith(FONT_URL), u);
  const devDoc = fakeDocument();
  DEV.installBrandFonts(devDoc);
  for (const m of devDoc.headNodes[0].textContent.matchAll(/url\(([^)]*)\)/g)) assert.ok(m[1].startsWith('/owl-brand/fonts/'), m[1]);
});

test('the font rules go into document.head once; <html> and <body> are never touched', () => {
  const doc = fakeDocument();
  PROD.installBrandFonts(doc);
  PROD.installBrandFonts(doc);
  assert.equal(doc.headNodes.length, 1);
  assert.equal(doc.headNodes[0].tagName, 'style');
  assert.equal(doc.headNodes[0].id, 'openwrt-router-owl-fonts');
  assert.match(doc.headNodes[0].textContent, /@font-face/);
});

// ── The committed bundle ──────────────────────────────────────────────────
test('the built bundle carries the brand: tokens on .owl-scope, no unscoped token block', () => {
  const js = readFileSync(DIST, 'utf8');
  // esbuild writes the string as a template literal (real line breaks) or with \n escapes
  assert.match(js, /\.owl-scope \{(?:\n|\\n) {2}color-scheme: dark;(?:\n|\\n) {2}--acid: #aaff00;/, 'scoped tokens in the bundle');
  assert.doesNotMatch(js, /:root\s*\{[^}]*--acid/, 'no token block left on :root');
  assert.doesNotMatch(js, /:root\{color-scheme/, 'the unscoped minified block of the first build');
});

test('the built bundle is built from the current theme layer and font list', () => {
  const js = readFileSync(DIST, 'utf8');
  const themeVars = [...new Set([...THEME_CSS.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/(--[\w-]+)\s*:/g)].map(m => m[1]))];
  const missing = themeVars.filter(v => !js.includes(`${v}:`));
  assert.deepEqual(missing, [], 'rebuild the bundle (npm run build)');
  for (const f of readFileSync(join(here, 'owlBrand.ts'), 'utf8').matchAll(/'([\w-]+\.woff2)'/g)) assert.ok(js.includes(f[1]), f[1]);
});

test('the built bundle requests nothing from outside and carries no font data', () => {
  const js = readFileSync(DIST, 'utf8');
  assert.doesNotMatch(js, /fonts\.googleapis|fonts\.gstatic/);
  assert.doesNotMatch(js, /data:font|\.woff2\?|\/@fs\//);
  assert.match(js, /url\(\.\/barlow-latin-400\.woff2\)/, 'font rules keep url(./…) for the runtime rewrite');  // only the shipped files: a name the integration does not serve would 404
  const named = new Set([...js.matchAll(/([A-Za-z0-9][\w-]*\.woff2)/g)].map(m => m[1]));
  assert.deepEqual([...named].sort(), [...PROD.OWL_FONT_FILES].sort());
});

test('the font module of the build carries the blocks of the shipped files only', () => {
  const src = S.fontFacesModuleSource(readFileSync(join(BRAND, 'fonts/fonts.css'), 'utf8'));
  const named = new Set([...src.matchAll(/url\(\.\/([\w.-]+\.woff2)\)/g)].map(m => m[1]));
  assert.deepEqual([...named].sort(), [...PROD.OWL_FONT_FILES].sort());
  assert.doesNotMatch(src, /latin-ext|googleapis|\/\*/);
});
