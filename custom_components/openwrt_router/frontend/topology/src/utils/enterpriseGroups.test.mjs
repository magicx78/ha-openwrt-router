// Groups above the Enterprise tabs (node:test).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/enterprise-groups-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from '../enterprise/registry'; export { EnterpriseView } from '../components/EnterpriseView';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

const view = () => renderToStaticMarkup(React.createElement(M.EnterpriseView));
const tab = (id, order) => M.registerEnterpriseTab({ id, title: `T-${id}`, order, component: () => id });

test('a row of groups, below it only the tabs of the open one; an entry opens its group', () => {
  tab('config', 10);
  assert.doesNotMatch(view(), /ent-groups/, 'one group needs no choice');
  tab('wifi', 40);
  tab('placement', 46);
  tab('brand-new', 90);
  assert.deepEqual(M.getEnterpriseGroups().map(g => [g.id, g.tabs.map(t => t.id)]), [
    ['routers', ['config']], ['wifi', ['wifi', 'placement']], ['more', ['brand-new']],
  ]);
  assert.match(view(), /aria-pressed="true">Router</);
  assert.doesNotMatch(view(), /T-placement/);
  M.openEnterpriseTab({ tab: 'placement', objectType: null, objectId: null, versionId: null, routerId: null });
  assert.match(view(), /aria-pressed="true">WLAN und Empfang<[^]*T-wifi[^]*aria-selected="true"[^>]*>T-placement/);
});

test('every module of the panel has a group', () => {
  const src = join(here, '..');
  const enterprise = join(src, 'enterprise');
  const files = [src, enterprise].flatMap(d => readdirSync(d, { withFileTypes: true }).filter(e => e.isDirectory()).map(e => join(d, e.name)));
  const named = new Set([...readFileSync(join(enterprise, 'registry.ts'), 'utf8').matchAll(/tabs: \[([^\]]+)\]/g)].flatMap(m => m[1].match(/[\w-]+/g)));
  let seen = 0;
  for (const dir of files) {
    if (!readdirSync(dir).includes('register.ts')) continue;
    const text = readFileSync(join(dir, 'register.ts'), 'utf8');
    if (!text.includes('registerEnterpriseTab({')) continue;
    const own = /registerEnterpriseTab\(\{\s*id: '([\w-]+)'/.exec(text)?.[1];
    const id = own ?? readdirSync(dir).map(f => (f.endsWith('Logic.ts') ? /TAB_ID = '([\w-]+)'/.exec(readFileSync(join(dir, f), 'utf8'))?.[1] : null)).find(Boolean);
    assert.ok(named.has(id), `${dir}: ${id}`);
    seen += 1;
  }
  assert.equal(seen, 16);
});
