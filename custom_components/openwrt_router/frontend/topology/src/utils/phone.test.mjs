// The phone rules of docs/panel-look.md: smallest text, folded footer and filters.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');
const outFile = join(SRC, '../node_modules/.cache/phone-test/bundle.mjs');
const CSS = readFileSync(join(SRC, 'topology.css'), 'utf8');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export { FilterFold } from './components/FilterFold';\nexport { GlobalFooter } from './components/GlobalFooter';", resolveDir: SRC, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

/** Drawings keep their own scale: sockets, lines of the map, single glyphs. */
const DRAWING = /\.sg-num|\.sw-port|\.sw-legend|\.rc-jack|\.edge-|chevron|warn-icon|icon-badge|stab-marker|anomaly-icon|\.port-device-group/;

test('no text below 11 px', () => {
  const files = readdirSync(SRC, { recursive: true }).filter(f => f.endsWith('.css') && !f.startsWith('cards'));
  assert.ok(files.length > 20);
  const small = [];
  for (const f of files) {
    const css = readFileSync(join(SRC, f), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
    for (const [, sel, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      const size = body.match(/font-size:\s*([\d.]+)px/);
      if (size && Number(size[1]) > 0 && Number(size[1]) < 11 && !DRAWING.test(sel)) small.push(`${relative('.', f)} ${sel.trim()} ${size[1]}`);
    }
  }
  assert.deepEqual(small, []);
});

test('the footer is one line on a phone and says the state there', () => {
  const data = { gateway: { id: 'g', name: 'G', status: 'online', wanTraffic: { downstream_bps: 28e6, upstream_bps: 9e5 } }, accessPoints: [], clients: [], switches: [], timestamp: '2026-01-01T10:00:00Z' };
  const html = renderToStaticMarkup(React.createElement(M.GlobalFooter, { data, onHighlightClient() {} }));
  assert.match(html, /<button type="button" class="global-footer__toggle" aria-expanded="false" aria-label="Zustand und Durchsatz: Alles in Ordnung">/);
  assert.match(CSS, /@media \(max-width: 480px\), \(max-height: 480px\) \{\s*\.global-footer__toggle \{\s*display: flex;/);
  assert.match(CSS, /\.global-footer:not\(\.open\) \.global-footer__grid \{ display: none; \}/);
});

test('folded filters say how many are active', () => {
  const fold = active => renderToStaticMarkup(React.createElement(M.FilterFold, { active }, 'x'));
  assert.match(fold(2), /aria-expanded="false"[^>]*>Filter · 2 aktiv ▾</);
  assert.match(fold(0), />Filter ▾</);
});
