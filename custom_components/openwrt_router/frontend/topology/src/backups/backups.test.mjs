// "Router-Sicherungen" in "Einfach" (node:test, rendered on the server).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/backups-test/bundle.mjs');
const read = file => readFileSync(join(here, file), 'utf8');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: {
      contents: [
        "export { BackupsCard, backupAll } from './BackupsCard';",
        "export { createMockConfigApi } from '../enterprise/config/configMock';",
        "export { ConfigDeleteDialog } from '../enterprise/config/ConfigVersionDialogs';",
        "export { ConfigVersionList } from '../enterprise/config/ConfigVersionList';",
      ].join('\n'),
      resolveDir: here, loader: 'ts',
    },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
    loader: { '.css': 'text' },
    plugins: [{ name: 'inline-css', setup(b) { b.onResolve({ filter: /\?inline$/ }, a => ({ path: join(a.resolveDir, a.path.replace(/\?inline$/, '')) })); } }],
  });
  M = await import(pathToFileURL(outFile).href);
});

const mock = () => M.createMockConfigApi('default', { delayMs: 0, saveBlob: () => {} });
const text = html => html.replace(/<style>[\s\S]*?<\/style>/g, ' ').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const html = (component, props) => renderToStaticMarkup(React.createElement(component, props));

test('the card names every backed-up router and offers comparing and encrypting', async () => {
  const api = mock();
  const overview = await api.overview();
  const out = text(html(M.BackupsCard, { api, initial: overview }));
  assert.match(out, /Router-Sicherungen/);
  for (const r of overview.routers) assert.ok(out.includes(r.name), r.name);
  assert.match(out, /Zwei Router vergleichen/);
  assert.match(out, /Sicherungen verschlüsseln/);
});

test('"Alle Router jetzt sichern": one after the other, a failure does not stop the rest', async () => {
  const seen = [];
  let running = 0;
  const api = { backup: async id => {
    assert.equal(++running, 1, 'never two at once');
    await new Promise(r => setTimeout(r, 1));
    running -= 1;
    seen.push(id);
    if (id === 'b') throw new Error('secret detail');
    return { backupId: id, created: true, status: 'ok' };
  } };
  const steps = [];
  const run = await M.backupAll(api, ['a', 'b', 'c'].map(id => ({ routerId: id, name: `Router ${id}` })), i => steps.push(i));
  assert.deepEqual([seen, steps, run.done], [['a', 'b', 'c'], [0, 1, 2], 2]);
  assert.deepEqual(run.failed.map(f => f.router.name), ['Router b']);
  assert.doesNotMatch(run.failed[0].message, /secret/);
  const part = await M.backupAll({ backup: async () => ({ backupId: 'x', created: true, status: 'partial' }) }, [{ routerId: 'a', name: 'A' }], () => {});
  assert.deepEqual([part.done, part.failed.length], [0, 1], 'half a backup is no backup');
  const overview = await mock().overview();
  assert.match(text(html(M.BackupsCard, { api: mock(), initial: overview })), /Alle Router jetzt sichern/);
  const off = { ...overview, routers: overview.routers.map(r => ({ ...r, enabled: false, versions: 1 })) };
  assert.doesNotMatch(text(html(M.BackupsCard, { api: mock(), initial: off })), /jetzt sichern/);
});

test('no card without routers or while another module keeps the backups', async () => {
  const api = mock();
  const overview = await api.overview();
  assert.equal(html(M.BackupsCard, { api, initial: { ...overview, routers: [] } }), '');
  assert.equal(html(M.BackupsCard, { api, initial: { ...overview, provider: 'other' } }), '');
});

test('the delete button is locked until the question is answered', async () => {
  const api = mock();
  const { routers: [router] } = await api.overview();
  const [version] = await api.versions(router.routerId);
  const out = html(M.ConfigDeleteDialog, { api, version, routerName: router.name, onClose() {}, onDeleted() {} });
  assert.match(text(out), /Am Router ändert sich nichts/);
  assert.match(out, /<button[^>]*disabled=""[^>]*>Endgültig löschen/);
});

test('a protected version cannot be deleted in "Experte"', async () => {
  const api = mock();
  const { routers: [router] } = await api.overview();
  const versions = await api.versions(router.routerId);
  const none = () => {};
  const out = html(M.ConfigVersionList, { api, versions, now: Date.now(), readOnly: false, enabled: true, onChanged: none,
    onExport: none, onRestore: none, onCompare: none, onNote: none, onDelete: none });
  const buttons = out.match(/<button[^>]*>Löschen …/g);
  assert.equal(buttons.length, versions.length);
  versions.forEach((v, i) => assert.equal(buttons[i].includes('disabled=""'), v.protected));
});

test('the card is for administrators, and nothing secret is logged or stored', () => {
  assert.match(read('../main.tsx'), /backups=\{this\._hass\?\.user\?\.is_admin === true \? this\._backups : undefined\}/);
  for (const file of ['BackupsCard.tsx', '../enterprise/config/ConfigEncryption.tsx', '../enterprise/config/ConfigUnlock.tsx',
    '../enterprise/config/ConfigVersionDialogs.tsx', '../enterprise/config/ConfigRouterCompare.tsx', '../enterprise/config/configArchive.ts']) {
    assert.doesNotMatch(read(file), /console\.|localStorage|sessionStorage|dangerouslySetInnerHTML/, file);
  }
});
