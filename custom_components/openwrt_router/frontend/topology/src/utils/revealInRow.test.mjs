// revealInRow (1.59.11): the active tab of a sideways scrolling row (phone
// tab bar, Enterprise sub-tabs) is brought into view. Pure offset rule; the
// DOM part (getBoundingClientRect, scrollTo) is not run here.
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = dirname(fileURLToPath(import.meta.url));
const outFile = join(here, '../../node_modules/.cache/reveal-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({
    stdin: { contents: "export * from './revealInRow';", resolveDir: here, loader: 'ts' },
    bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent',
  });
  M = await import(pathToFileURL(outFile).href);
});

// The measured 1.59.10 bar: ten 44 px tabs (440 px) on a 375 px phone.
const bar = (scrollLeft = 0, clientWidth = 375) => ({ scrollLeft, clientWidth, scrollWidth: 440 });
const tab = i => [i * 44, 44];

test('the last tab ("Einst.") is scrolled fully into view, as far as the bar goes', () => {
  assert.equal(M.revealScrollLeft(bar(), ...tab(9)), 65);       // 440 - 375
  assert.equal(M.revealScrollLeft(bar(0, 360), ...tab(9)), 80); // 440 - 360
});

test('the half-visible "Enterprise" tab is moved clear of the shadow at the edge', () => {
  // tab 8 spans 352..396, the edge is 375: needs 396 + 24 - 375 = 45
  assert.equal(M.revealScrollLeft(bar(), ...tab(8)), 45);
});

test('scrolling back: a tab left of the view comes in with the margin', () => {
  assert.equal(M.revealScrollLeft(bar(65), ...tab(1)), 20);  // 44 - 24
  assert.equal(M.revealScrollLeft(bar(65), ...tab(0)), 0);   // never below 0
});

test('a tab that is already clear of both edges does not move the bar', () => {
  assert.equal(M.revealScrollLeft(bar(), ...tab(3)), null);
});

test('a row that fits (desktop, wide phone) never scrolls', () => {
  assert.equal(M.revealScrollLeft({ scrollLeft: 0, clientWidth: 480, scrollWidth: 480 }, ...tab(9)), null);
  assert.equal(M.revealScrollLeft({ scrollLeft: 0, clientWidth: 1200, scrollWidth: 600 }, 560, 40), null);
});

test('the Enterprise row measured on the real instance: "Self-Healing" comes into view', () => {
  // .ent-tabs scrollWidth 725 > clientWidth 355; a tab at 600..700
  assert.equal(M.revealScrollLeft({ scrollLeft: 0, clientWidth: 355, scrollWidth: 725 }, 600, 100), 369);
});
