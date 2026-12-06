// Client Stability timeline: a measurement gap (no fresh client list, or
// Home Assistant not running, e.g. a restart) is "nicht beobachtet", never a
// disconnect and never the raw state name "gap". Values invented.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/stability-gap-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export { TimelineBar, StripBar } from '../components/StabilityCharts';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', jsx: 'automatic', outfile: outFile, logLevel: 'silent',
    external: ['react', 'react-dom'], define: { 'import.meta.env.DEV': 'false' },
  });
  M = await import(pathToFileURL(outFile).href);
});

test('timeline gap segment is titled "nicht beobachtet"', () => {
  const html = renderToStaticMarkup(React.createElement(M.TimelineBar, {
    segments: [
      { start: 0, end: 3600, state: 'online' },
      { start: 3600, end: 3750, state: 'gap' },
      { start: 3750, end: 7200, state: 'online' },
    ],
    start: 0, end: 7200, markers: [],
  }));
  assert.match(html, /<title>nicht beobachtet · /);
  assert.doesNotMatch(html, /<title>gap · /);
  assert.doesNotMatch(html, /<title>offline/);
});
