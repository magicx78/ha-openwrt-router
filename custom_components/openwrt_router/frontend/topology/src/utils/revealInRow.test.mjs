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

// Review of PR #158, finding 1: a quick second change while the bar still
// glides to its last target. 375 px, "Einst." asked for 65; about 100 ms in
// the bar stands at 10 and "Geräte" (44..88) is tapped. Measured against the
// current position it looks visible (null), the old glide ends at 65 and
// "Geräte" lands at -21..23, half under the edge. Measured against the
// running target it is brought back to 20.
test('a change during a running glide is measured against the glide target', () => {
  const row = bar(10);
  assert.equal(M.revealScrollLeft(row, ...tab(1), 24, 65), 20);
  // the glide target already shows the new tab: no new scroll, the glide ends there
  assert.equal(M.revealScrollLeft(row, ...tab(8), 24, 65), null);
});

test('the running target counts only while the row has not reached it and it is fresh', () => {
  assert.equal(M.glideBase(10, { target: 65, at: 1000 }, 1100), 65);
  assert.equal(M.glideBase(65, { target: 65, at: 1000 }, 1100), 65);   // arrived
  assert.equal(M.glideBase(30, { target: 65, at: 1000 }, 3000), 30);   // stale: hand scroll took over
  assert.equal(M.glideBase(30, undefined, 1100), 30);
});

// Finding 7: an item wider than the row minus both margins is aligned at
// its start (its label begins there), never at its end.
test('an item wider than the visible part is aligned at its start', () => {
  const row = { scrollLeft: 0, clientWidth: 200, scrollWidth: 800 };
  assert.equal(M.revealScrollLeft(row, 300, 180), 276);              // 300 - 24
  assert.equal(M.revealScrollLeft({ ...row, scrollLeft: 276 }, 300, 180), null);
  assert.equal(M.revealScrollLeft({ ...row, scrollLeft: 500 }, 300, 180), 276); // from the right, too
});

// Finding 2: after a rotation or a resize (column layout above 480 px <->
// bottom bar) the active tab is brought back, without animation, only when
// the row's width really changed; the observer is disconnected on cleanup.
class FakeRO {
  static last;
  constructor(cb) { this.cb = cb; this.observed = []; this.disconnected = false; FakeRO.last = this; }
  observe(el) { this.observed.push(el); }
  disconnect() { this.disconnected = true; }
  fire(width) { this.cb([{ contentRect: { width } }]); }
}

test('width observer: reveals only on a real width change and disconnects on cleanup', () => {
  const row = { clientWidth: 48 };
  const calls = [];
  const stop = M.observeRowWidth(row, () => calls.push('reveal'), FakeRO);
  const ro = FakeRO.last;
  assert.deepEqual(ro.observed, [row]);
  ro.fire(48);                 // the first tick after observe(): same width
  ro.fire(48);
  assert.equal(calls.length, 0);
  ro.fire(375);                // column layout -> bottom bar
  ro.fire(375);
  assert.equal(calls.length, 1);
  ro.fire(812);                // rotated
  assert.equal(calls.length, 2);
  stop();
  assert.equal(ro.disconnected, true);
  ro.fire(375);                // a late tick after cleanup does nothing
  assert.equal(calls.length, 2);
});

test('width observer: without ResizeObserver it quietly does nothing', () => {
  const stop = M.observeRowWidth({ clientWidth: 100 }, () => { throw new Error('called'); }, undefined);
  assert.equal(typeof stop, 'function');
  stop();
  assert.doesNotThrow(() => M.observeRowWidth(null, () => {}, FakeRO)());
});
