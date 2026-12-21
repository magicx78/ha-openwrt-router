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
  const g = { start: 0, target: 65, at: 1000 };
  assert.equal(M.glideBase(10, g, 1100), 65);
  assert.equal(M.glideBase(65, g, 1100), 65);   // arrived
  assert.equal(M.glideBase(30, g, 3000), 30);   // stale: hand scroll took over
  assert.equal(M.glideBase(30, undefined, 1100), 30);
});

// Review of PR #158, rest A (1.59.13): an aborted glide must not stay the
// base for a whole second. The target counts only while scrollLeft lies
// between the glide's start and target.
test('an aborted glide is no base once the row left the way between start and target', () => {
  const right = { start: 10, target: 65, at: 1000 };
  assert.equal(M.glideBase(40, right, 1100), 65);  // on its way
  assert.equal(M.glideBase(5, right, 1100), 5);    // the hand pulled it back past the start
  assert.equal(M.glideBase(80, right, 1100), 80);  // the hand pushed it past the target
  const left = { start: 65, target: 20, at: 1000 };
  assert.equal(M.glideBase(40, left, 1100), 20);   // gliding back to the left
  assert.equal(M.glideBase(70, left, 1100), 70);
  assert.equal(M.glideBase(10, left, 1100), 10);
});

// A fake row of the phone bar (scrollWidth 440, clientWidth 375) with the
// DOM parts revealInRow uses; items are given by their content start.
function fakeRow(scrollLeft = 0) {
  const row = {
    scrollLeft, clientWidth: 375, scrollWidth: 440, listeners: {}, scrolls: [],
    getBoundingClientRect: () => ({ left: 0, width: 375 }),
    scrollTo(o) { this.scrolls.push(o); },
    addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); },
    fire(type) { for (const fn of this.listeners[type] ?? []) fn(); },
  };
  return row;
}
const item = (row, i) => ({ getBoundingClientRect: () => ({ left: i * 44 - row.scrollLeft, width: 44 }) });

for (const type of ['wheel', 'pointercancel', 'scrollend']) {
  test(`a ${type} on the row drops the stored glide`, () => {
    const row = fakeRow();
    M.revealInRow(row, item(row, 9), true);          // glide to 65
    assert.deepEqual(row.scrolls, [{ left: 65, behavior: 'smooth' }]);
    row.scrollLeft = 10;                              // the hand stopped it here
    row.fire(type);
    M.revealInRow(row, item(row, 1), true);          // "Geräte" 44..88 is visible from 10
    assert.equal(row.scrolls.length, 1, 'measured against the old target');
  });
}

test('without an abort a tap during the glide is still measured against its target', () => {
  const row = fakeRow();
  M.revealInRow(row, item(row, 9), true);
  row.scrollLeft = 10;
  row.fire('pointerdown');                          // the tap on the next tab itself
  M.revealInRow(row, item(row, 1), true);
  assert.deepEqual(row.scrolls[1], { left: 20, behavior: 'smooth' });
});

test('the glide clock is performance.now, not the wall clock', async () => {
  const { readFileSync } = await import('node:fs');
  const src = readFileSync(join(here, 'revealInRow.ts'), 'utf8');
  assert.match(src, /performance\.now\(\)/);
  assert.doesNotMatch(src, /Date\.now\(\)/);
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

// Rest B (1.59.13): a scroll bar that appears changes the width by a few
// pixels; that is no rotation and must not move the row.
test('width observer: a change of a few pixels (a scroll bar) is ignored', () => {
  const row = { clientWidth: 375 };
  const calls = [];
  M.observeRowWidth(row, () => calls.push('reveal'), FakeRO);
  const ro = FakeRO.last;
  ro.fire(360);                // a 15 px scroll bar appears
  ro.fire(375);                // and goes again
  ro.fire(375 - M.ROW_WIDTH_STEP_PX + 1);
  assert.equal(calls.length, 0);
  ro.fire(812);                // rotated
  assert.equal(calls.length, 1);
  ro.fire(800);                // 12 px against the new width: nothing
  assert.equal(calls.length, 1);
  ro.fire(375);
  assert.equal(calls.length, 2);
  assert.equal(M.ROW_WIDTH_STEP_PX, 20);
});

test('width observer: without ResizeObserver it quietly does nothing', () => {
  const stop = M.observeRowWidth({ clientWidth: 100 }, () => { throw new Error('called'); }, undefined);
  assert.equal(typeof stop, 'function');
  stop();
  assert.doesNotThrow(() => M.observeRowWidth(null, () => {}, FakeRO)());
});
