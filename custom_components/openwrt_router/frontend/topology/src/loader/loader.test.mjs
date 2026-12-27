// The two loaders (docs/panel-language.md): which bundle they load, and that the
// panel hands Home Assistant's properties on and follows a change of language.
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const until = async ok => { for (let i = 0; i < 200 && !ok(); i += 1) await new Promise(r => setTimeout(r, 10)); assert.ok(ok()); };

/** The built loader in a folder of its own, next to small stand-ins for the bundles. */
async function start(t, loader, bundles) {
  const dir = mkdtempSync(join(tmpdir(), 'loader-'));
  t.after(() => rmSync(dir, { recursive: true }));
  await build({ entryPoints: [fileURLToPath(new URL(`${loader}.ts`, import.meta.url))], bundle: true, format: 'esm', outfile: join(dir, 'loader.mjs') });
  writeFileSync(join(dir, 'package.json'), '{"type":"module"}');
  globalThis.loaded = [];
  for (const name of bundles) writeFileSync(join(dir, name), `loaded.push(${JSON.stringify(name)} + new URL(import.meta.url).search);`);
  await import(`${pathToFileURL(join(dir, 'loader.mjs'))}?v=7`);
}

function fakePanelDom() {
  const defined = new Map();
  globalThis.HTMLElement = class { style = {}; children = []; replaceChildren(...c) { this.children = c; } };
  globalThis.customElements = { get: n => defined.get(n), define: (n, c) => defined.set(n, c) };
  globalThis.document = { createElement: tag => ({ tag }) };
  return defined;
}

test('panel: the language of the profile decides, and a change swaps the bundle', async t => {
  const defined = fakePanelDom();
  await start(t, 'panelLoader', ['topology-bundle.js', 'topology-bundle.en.js']);
  const panel = new (defined.get('openwrt-topology-panel'))();
  panel.connectedCallback();
  panel.narrow = true;
  const german = { language: 'de-CH' };
  panel.hass = german;
  await until(() => panel.children.length);
  assert.deepEqual(loaded, ['topology-bundle.js?v=7'], 'only the German bundle, with the version of the loader');
  assert.deepEqual(panel.children, [{ tag: 'openwrt-topology-panel-de', narrow: true, hass: german }]);

  const english = { language: 'en', locale: { language: 'en-GB' } };
  panel.hass = english;
  await until(() => panel.children[0].tag.endsWith('-en'));
  panel.route = '/x';
  assert.deepEqual(panel.children, [{ tag: 'openwrt-topology-panel-en', narrow: true, hass: english, route: '/x' }]);
  assert.deepEqual(loaded, ['topology-bundle.js?v=7', 'topology-bundle.en.js?v=7']);
});

test('panel: other languages get English; a bundle that cannot load leaves a message', async t => {
  const defined = fakePanelDom();
  t.mock.method(console, 'error', () => {});
  await start(t, 'panelLoader', ['topology-bundle.js']);
  const panel = new (defined.get('openwrt-topology-panel'))();
  panel.hass = { language: 'fr' };
  await until(() => panel.textContent);
  assert.match(panel.textContent, /could not be loaded/);
  panel.hass = { language: 'de' };
  await until(() => panel.children.length);
  assert.equal(panel.children[0].tag, 'openwrt-topology-panel-de');
});

test('panel: a dashboard card can say where the panel starts', async t => {
  const defined = fakePanelDom();
  await start(t, 'panelLoader', ['topology-bundle.js']);
  const panel = new (defined.get('openwrt-topology-panel'))();
  const wanted = { view: 'expert', tab: 'enterprise', module: 'security' };
  panel.start = wanted;
  panel.hass = { language: 'de' };
  await until(() => panel.children.length);
  assert.equal(panel.children[0].start, wanted);
});

for (const [what, hass, expected] of [
  ['the profile wins over the browser', { language: 'en', callWS: async m => (assert.deepEqual(m, { type: 'frontend/get_user_data', key: 'language' }), { value: { language: 'de' } }) }, 'router-cards.js?v=7'],
  ['nothing saved in the profile: the language in use', { language: 'nl', callWS: async () => ({ value: null }) }, 'router-cards.en.js?v=7'],
  ['the question fails: the language in use', { language: 'de', callWS: async () => { throw new Error('no'); } }, 'router-cards.js?v=7'],
]) {
  test(`cards: ${what}`, async t => {
    globalThis.document = { querySelector: () => ({ hass }) };
    await start(t, 'cardsLoader', ['router-cards.js', 'router-cards.en.js']);
    await until(() => loaded.length);
    assert.deepEqual(loaded, [expected]);
  });
}
