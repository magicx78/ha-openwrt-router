// The check of the shipped panel files (scripts/check_panel_build.mjs) notices
// every kind of difference, and both languages are in the files meant for them.
//
// Works on copies of frontend/dist/: an untouched copy stands for the clean
// build, so no build is needed here.  The build itself runs in the next step
// of the job "frontend" (tests.yaml) and in "scripts/test.sh frontend".
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { appendFileSync, cpSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { compare, DIST, SHIPPED } from '../../scripts/check_panel_build.mjs';

const SCRIPT = fileURLToPath(new URL('../../scripts/check_panel_build.mjs', import.meta.url));
const EN = join(DIST, '..', 'topology', 'i18n', 'en');

function copies(t) {
  const dir = mkdtempSync(join(tmpdir(), 'panel-copy-'));
  t.after(() => rmSync(dir, { recursive: true }));
  const [built, shipped] = ['built', 'shipped'].map(name => join(dir, name));
  for (const to of [built, shipped]) cpSync(DIST, to, { recursive: true });
  return { built, shipped };
}
const run = (built, dist) => spawnSync(process.execPath, [SCRIPT, '--built', built, '--dist', dist], { encoding: 'utf8' });

test('dist/ holds exactly the seven files the integration ships', () => {
  assert.deepEqual(readdirSync(DIST).sort(), SHIPPED);
  assert.equal(SHIPPED.length, 7);
});

test('an untouched copy passes', t => {
  const { built, shipped } = copies(t);
  assert.deepEqual(compare(built, shipped), []);
  const { status, stdout } = run(built, shipped);
  assert.equal(status, 0);
  assert.match(stdout, /7 files, byte for byte/);
});

for (const name of SHIPPED) {
  test(`${name}: one changed byte of the same length is found and named`, t => {
    const { built, shipped } = copies(t);
    const bytes = readFileSync(join(shipped, name));
    const at = bytes.length >> 1;
    bytes[at] ^= 1;
    writeFileSync(join(shipped, name), bytes);
    const problems = compare(built, shipped);
    assert.equal(problems.length, 1);
    assert.ok(problems[0].startsWith(`${name}: differs from byte ${at} on`), problems[0]);
  });

  test(`${name}: missing in dist/, or no longer built`, t => {
    const { built, shipped } = copies(t);
    rmSync(join(shipped, name));
    assert.deepEqual(compare(built, shipped), [`${name}: missing in dist/`]);
    // gone on both sides: the two folders agree, the panel is broken all the same
    rmSync(join(built, name));
    assert.deepEqual(compare(built, shipped), [`${name}: the build no longer makes this file`]);
  });
}

test('a cut-off or longer file is found', t => {
  const { built, shipped } = copies(t);
  writeFileSync(join(shipped, 'topology-bundle.js'), '');
  appendFileSync(join(shipped, 'router-cards.js'), '\n');
  assert.deepEqual(compare(built, shipped).map(p => p.split(':')[0]), ['router-cards.js', 'topology-bundle.js']);
});

test('a leftover in dist/ is found, hidden or in a subfolder too', t => {
  const { built, shipped } = copies(t);
  mkdirSync(join(shipped, 'assets'));
  for (const name of ['old-bundle.js', '.hidden', 'assets/font.woff2']) writeFileSync(join(shipped, name), 'x');
  assert.deepEqual(compare(built, shipped), ['.hidden', 'assets/font.woff2', 'old-bundle.js'].map(n => `${n}: in dist/, but no build makes it`));
});

test('a file the build makes for the first time must be listed', t => {
  const { built, shipped } = copies(t);
  for (const dir of [built, shipped]) writeFileSync(join(dir, 'chunk.js'), 'x');
  assert.deepEqual(compare(built, shipped), ['chunk.js: new file, add it to SHIPPED in scripts/check_panel_build.mjs']);
});

test('the command fails on a stale copy, and differently when it could not check', t => {
  const { built, shipped } = copies(t);
  appendFileSync(join(shipped, 'topology-bundle.en.js'), ' ');
  const stale = run(built, shipped);
  assert.equal(stale.status, 1);
  assert.match(stale.stderr, /topology-bundle\.en\.js: differs from byte/);
  assert.match(stale.stderr, /npm run build/);
  assert.equal(run(join(built, 'nowhere'), shipped).status, 2);
  assert.equal(run(built, join(shipped, 'nowhere')).status, 2);
});

// Sentences without placeholders or escapes stand in the bundle as written.
const sentences = Object.assign({}, ...readdirSync(EN).filter(f => f.endsWith('.json') && !f.startsWith('_')).map(f => JSON.parse(readFileSync(join(EN, f), 'utf8'))));
const pairs = Object.entries(sentences).filter(([de, en]) => typeof en === 'string' && de !== en && de.length > 25 && en.length > 25 && !/[{"'`\\\n]/.test(de + en));
/** How many of the sentences a file holds in German and in English. */
function count(name) {
  const text = readFileSync(join(DIST, name), 'utf8');
  return { de: pairs.filter(([de]) => text.includes(de)).length, en: pairs.filter(([, en]) => text.includes(en)).length };
}

test('each bundle speaks its language', () => {
  // A few texts stand in both languages in the source itself ({de: …, en: …}), hence not zero.
  for (const [stem, least] of [['topology-bundle', 1000], ['router-cards', 30]]) {
    const german = count(`${stem}.js`);
    const english = count(`${stem}.en.js`);
    assert.ok(german.de >= least && german.en < german.de / 20, `${stem}.js: ${JSON.stringify(german)}`);
    assert.ok(english.en >= least && english.de < english.en / 20, `${stem}.en.js: ${JSON.stringify(english)}`);
  }
});

test('each bundle registers the element its loader creates', () => {
  const text = name => readFileSync(join(DIST, name), 'utf8');
  for (const [name, own, other] of [['topology-bundle.js', 'de', 'en'], ['topology-bundle.en.js', 'en', 'de']]) {
    assert.ok(text(name).includes(`openwrt-topology-panel-${own}`), name);
    assert.ok(!text(name).includes(`openwrt-topology-panel-${other}`), name);
  }
  // the loaders add ".en.js" or ".js" to this name (src/loader/language.ts)
  assert.ok(text('topology-panel.js').includes('"topology-bundle"'));
  assert.ok(text('router-cards-loader.js').includes('"router-cards"'));
});
