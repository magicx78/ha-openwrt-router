// Layout rules found in the browser check (1.49.3): stylesheet checks in the
// style of the render tests, for config.css (shared by all Enterprise tabs)
// and the Enterprise block of topology.css.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SURFACES, contrast } from '../../brand/brandColors.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const configCss = readFileSync(join(here, 'config.css'), 'utf8');
const topoCss = readFileSync(join(here, '../../topology.css'), 'utf8');

test('router and version rows become cards until their columns fit (no cut-off buttons at 768 / 1024 px)', () => {
  const bp = Number(/@container cfgrows \(max-width: (\d+)px\)/.exec(configCss)[1]);
  // narrowest the table rows fit in: sum of minmax floors + fixed tracks + gaps + padding
  for (const sel of ['cfg-rrow', 'cfg-vrow']) {
    const cols = new RegExp(`\\.${sel} \\{[^}]*grid-template-columns: ([^;]+);`).exec(configCss)[1];
    const tracks = cols.match(/minmax\((\d+)px|(?<![(\d])(\d+)px/g).map(t => Number(/(\d+)/.exec(t)[1]));
    const need = tracks.reduce((a, b) => a + b, 0) + (tracks.length - 1) * 8 + 20;
    assert.ok(bp >= need, `${sel}: needs ${need} px, cards below ${bp} px`);
  }
});

test('labels inside the Enterprise tabs are readable (muted text at least 4.5:1)', () => {
  // 1.49.3 needed a lighter override (50 % white, about 5:1) here; since the
  // IoT OWL theme the panel's own --text-muted is at least 4.5:1 on every
  // surface, so no tab may darken it again
  assert.doesNotMatch(configCss.replace(/\/\*[\s\S]*?\*\//g, ''), /--text-muted\s*:/);
  for (const bg of SURFACES) assert.ok(contrast('--text-muted', bg) >= 4.5, bg);
});

test('the always-dark panel asks for dark native controls', () => {
  assert.match(topoCss, /\.topo-app \{[^}]*color-scheme: dark;/);
});

test('Enterprise sub-tabs are 40 px touch targets on phones', () => {
  assert.match(topoCss, /@media \(max-width: 600px\) \{\s*\/\*[^*]*\*\/\s*\.ent-tab \{ min-height: 40px; \}/);
});
