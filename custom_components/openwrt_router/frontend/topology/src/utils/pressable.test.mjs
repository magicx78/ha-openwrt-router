// Everything that reacts to a click also works from the keyboard (docs/panel-look.md).
import { test, before } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, relative, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
import ts from 'typescript';

const SRC = join(dirname(fileURLToPath(import.meta.url)), '..');
const outFile = join(SRC, '../node_modules/.cache/pressable-test/bundle.mjs');

let M;
before(async () => {
  mkdirSync(dirname(outFile), { recursive: true });
  await build({ entryPoints: [join(SRC, 'utils/pressable.ts')], bundle: true, format: 'esm', platform: 'node', outfile: outFile, logLevel: 'silent' });
  M = await import(pathToFileURL(outFile).href);
});

const event = (key, own = true) => {
  const calls = [];
  const el = {};
  return { key, calls, currentTarget: el, target: own ? el : {}, preventDefault: () => calls.push('prevent'), stopPropagation: () => calls.push('stop') };
};

test('Enter and Space press, other keys and keys from inside do not', () => {
  let n = 0;
  const p = M.pressable(() => { n += 1; });
  assert.equal(p.role, 'button');
  assert.equal(p.tabIndex, 0);
  const space = event(' ');
  p.onKeyDown(event('Enter')); p.onKeyDown(space); p.onClick(event());
  assert.equal(n, 3);
  assert.deepEqual(space.calls, ['prevent'], 'Space must not scroll the list');
  p.onKeyDown(event('Tab')); p.onKeyDown(event('Enter', false)); p.onKeyDown({ ...event('Enter'), repeat: true });
  assert.equal(n, 3);
});

test('stop keeps the press away from the surface below', () => {
  const p = M.pressable(() => {}, { stop: true });
  const click = event(); const key = event('Enter');
  p.onClick(click); p.onKeyDown(key);
  assert.deepEqual(click.calls, ['stop']);
  assert.deepEqual(key.calls, ['prevent', 'stop']);
});

const NATIVE = new Set(['button', 'a', 'input', 'select', 'textarea', 'label', 'summary', 'option']);
/** Mouse only on purpose: the same thing has a way from the keyboard. */
const MOUSE_ONLY = {
  'TopologyView.tsx div': 'empty map: a click clears the selection, the panel has its close button and Escape',
  'components/ConnectionLayer.tsx path': 'the tab "Verkabelung" lists every cable',
  'components/Minimap.tsx svg': 'moves the map; focusing a card brings it into view',
  'glossary/Glossary.tsx dialog': 'click beside the dialog; Escape closes it',
  'routercard/RouterCard.tsx div': 'Enter on the head of the card does the same',
};

const files = dir => readdirSync(dir, { withFileTypes: true }).flatMap(e => {
  const p = join(dir, e.name);
  return e.isDirectory() ? files(p) : e.name.endsWith('.tsx') ? [p] : [];
});

/** onClick on an element that is no control and has no keyboard handling. */
function bare(name, code) {
  const out = [];
  const src = ts.createSourceFile(name, code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const visit = node => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText(src);
      const props = new Set(node.attributes.properties.map(p => p.name?.getText(src)));
      const complete = ['role', 'tabIndex', 'onKeyDown'].every(k => props.has(k));
      if (/^[a-z]/.test(tag) && !NATIVE.has(tag) && props.has('onClick') && !complete) out.push(`${name} ${tag}`);
    }
    ts.forEachChild(node, visit);
  };
  visit(src);
  return out;
}

test('the rule finds a bare onClick and accepts the ways that work', () => {
  assert.deepEqual(bare('x.tsx', 'const a = <div onClick={f}>x</div>;'), ['x.tsx div']);
  assert.deepEqual(bare('x.tsx', 'const a = <div role="button" onClick={f} />;'), ['x.tsx div']);
  assert.deepEqual(bare('x.tsx', 'const a = <><button onClick={f} /><div {...pressable(f)} /><g role="button" tabIndex={0} onKeyDown={k} onClick={f} /><Row onClick={f} /></>;'), []);
});

test('no element reacts to a click only', () => {
  const found = files(SRC).flatMap(f => bare(relative(SRC, f).split(sep).join('/'), readFileSync(f, 'utf8')));
  assert.deepEqual(found.filter(x => !(x in MOUSE_ONLY)), [], 'use a <button>, pressable() or row-open');
  assert.deepEqual(Object.keys(MOUSE_ONLY).filter(x => !found.includes(x)), [], 'entry no longer needed');
});
