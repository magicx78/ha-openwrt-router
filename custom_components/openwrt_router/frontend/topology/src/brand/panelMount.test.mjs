// The panel element as it mounts (node:test): main.tsx bundled in memory with
// esbuild like `vite build` (import.meta.env.DEV false, the virtual modules of
// vite.config.ts), React's root stubbed, and a minimal DOM. Nothing is written
// to disk. Review of PR #94: the brand class was only checked as source text,
// so "added, then cleared with this.className = ''" went unnoticed; and a
// brand check that throws at load time would leave HA without any panel.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const SRC = join(here, '..');
const BRAND = join(here, '../../../owl-brand');
const BUNDLE_URL = 'https://ha.example/openwrt_router_topology/dist/topology-bundle.js?v=x';
const toModule = code => import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);

async function scopeModule() {
  const out = await build({ entryPoints: [join(here, 'scopeTokens.ts')], bundle: true, write: false, format: 'esm', platform: 'neutral', logLevel: 'silent' });
  return toModule(out.outputFiles[0].text);
}

/** main.tsx as the production build sees it; `tokensSource` replaces virtual:owl-tokens. */
async function bundleMain(tokensSource) {
  const S = await scopeModule();
  const plugin = {
    name: 'panel-mount-test',
    setup(b) {
      b.onResolve({ filter: /\.css\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')), namespace: 'css-inline' }));
      b.onLoad({ filter: /.*/, namespace: 'css-inline' }, a => ({ contents: readFileSync(a.path, 'utf8'), loader: 'text' }));
      b.onResolve({ filter: /^virtual:owl-(tokens|font-faces)$/ }, a => ({ path: a.path, namespace: 'owl-virtual' }));
      b.onLoad({ filter: /.*/, namespace: 'owl-virtual' }, a => ({
        contents: a.path === 'virtual:owl-tokens'
          ? (tokensSource ?? S.tokensModuleSource(readFileSync(join(BRAND, 'tokens/owl-tokens.css'), 'utf8')))
          : S.fontFacesModuleSource(readFileSync(join(BRAND, 'fonts/fonts.css'), 'utf8')),
        loader: 'js',
      }));
      // React's root is not under test: render and unmount do nothing
      b.onResolve({ filter: /^react-dom\/client$/ }, () => ({ path: 'react-dom-client', namespace: 'stub' }));
      b.onLoad({ filter: /.*/, namespace: 'stub' }, () => ({
        contents: 'export function createRoot() { return { render() {}, unmount() {} }; }', loader: 'js',
      }));
    },
  };
  const out = await build({
    entryPoints: [join(SRC, 'main.tsx')],
    bundle: true, write: false, format: 'esm', platform: 'browser', logLevel: 'silent',
    jsx: 'automatic',
    define: { 'import.meta.env.DEV': 'false', 'import.meta.url': JSON.stringify(BUNDLE_URL), 'process.env.NODE_ENV': '"production"' },
    plugins: [plugin],
  });
  return out.outputFiles[0].text;
}

/** A minimal DOM: elements with style, className/classList and children; customElements; document.head. */
function installDom() {
  class Node {
    constructor(tag = 'div') { this.tagName = tag; this.children = []; this.style = { cssText: '' }; this._cls = ''; this.id = ''; this.textContent = ''; }
    get className() { return this._cls; }
    set className(v) { this._cls = String(v); }
    get classList() {
      const self = this;
      const list = () => self._cls.split(/\s+/).filter(Boolean);
      return {
        add: (...c) => { self._cls = [...new Set([...list(), ...c])].join(' '); },
        remove: (...c) => { self._cls = list().filter(x => !c.includes(x)).join(' '); },
        contains: c => list().includes(c),
      };
    }
    appendChild(el) { this.children.push(el); return el; }
    setAttribute() {}
    addEventListener() {}
    removeEventListener() {}
  }
  const defined = new Map();
  const headNodes = [];
  const byId = new Map();
  globalThis.HTMLElement = class extends Node { constructor() { super('openwrt-topology-panel-de'); } };
  globalThis.customElements = { get: n => defined.get(n), define: (n, c) => defined.set(n, c) };
  globalThis.document = {
    createElement: tag => new Node(tag),
    getElementById: id => byId.get(id) ?? null,
    head: { appendChild: el => { headNodes.push(el); if (el.id) byId.set(el.id, el); return el; } },
    get documentElement() { throw new Error('the panel must not touch <html>'); },
    get body() { throw new Error('the panel must not touch <body>'); },
    addEventListener() {},
    removeEventListener() {},
    visibilityState: 'visible',
  };
  globalThis.location = { search: '', href: 'https://ha.example/openwrt-topology' };
  globalThis.window = globalThis;
  globalThis.addEventListener ??= () => {};
  globalThis.removeEventListener ??= () => {};
  return { defined, headNodes };
}

async function mountPanel(tokensSource) {
  const dom = installDom();
  const errors = [];
  const origError = console.error;
  console.error = (...a) => errors.push(a.join(' '));
  try {
    await toModule(await bundleMain(tokensSource));
    const Panel = dom.defined.get('openwrt-topology-panel-de');
    assert.ok(Panel, 'the panel element is registered');
    const el = new Panel();
    el.connectedCallback();
    el.disconnectedCallback();
    return { el, errors, dom };
  } finally {
    console.error = origError;
  }
}

test('the mounted panel element carries the brand class, its stylesheet and the fonts', async () => {
  const { el, errors, dom } = await mountPanel();
  assert.ok(el.classList.contains('owl-scope'), `class after mount: "${el.className}"`);
  const style = el.children.find(c => c.tagName === 'style');
  assert.ok(style, 'the panel stylesheet is appended to the element');
  assert.match(style.textContent, /^\.owl-scope \{\s*color-scheme: dark;\s*--acid: #aaff00;/);
  assert.doesNotMatch(style.textContent, /:root\s*\{[^}]*--acid/);
  const fonts = dom.headNodes.find(n => n.id === 'openwrt-router-owl-fonts');
  assert.ok(fonts, 'the @font-face rules are in document.head');
  for (const m of fonts.textContent.matchAll(/url\(([^)]*)\)/g)) assert.ok(m[1].startsWith('https://ha.example/openwrt_router_topology/owl-brand/fonts/'), m[1]);
  assert.deepEqual(errors, []);
});

test('unscoped tokens in a bundle: the panel still registers and mounts, the problem is logged', async () => {
  const { el, errors } = await mountPanel(`export default ${JSON.stringify(':root{--acid:#aaff00}')};`);
  assert.ok(el.classList.contains('owl-scope'));
  assert.equal(errors.length, 1);
  assert.match(errors[0], /brand tokens are not on \.owl-scope/);
});
