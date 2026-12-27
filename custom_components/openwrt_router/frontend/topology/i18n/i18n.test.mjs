// Every text of the panel and the cards needs an English one (docs/panel-language.md).
// A new German text without an entry in i18n/en/*.json fails here.
import assert from 'node:assert/strict';
import { globSync } from 'node:fs';
import test from 'node:test';
import { build } from 'esbuild';
import ts from 'typescript';
import { englishTexts, isMock, loadCatalogue, messagesOfFile, ROOT, srcPath, translate } from './transform.mjs';

const { texts, overrides } = loadCatalogue();
const text = value => (typeof value === 'object' && value !== null ? value.text : value);
const inner = value => (typeof value === 'object' && value !== null ? value.in : {});
const words = s => s.replace(/\{\w+\}/g, ' ').toLowerCase().match(/\p{L}{2,}/gu) ?? [];

// The loaders name both languages themselves and never go through the plugin.
const files = globSync(`${ROOT}/src/**/*.{ts,tsx}`).filter(f => !isMock(f) && !srcPath(f).startsWith('src/loader/')).sort();
const used = files.flatMap(f => messagesOfFile(f).map(m => ({ ...m, file: srcPath(f), line: m.node.getSourceFile().getLineAndCharacterOfPosition(m.node.getStart()).line + 1 })));

/** Reads like a text: JSX, an umlaut, a capitalised word (also in "LAN-Kabel"), WLAN or two words in a row. */
function isText({ kind, key }) {
  const plain = key.replace(/\{\d+\}/g, '');
  return kind === 'jsx' || !/\p{L}/u.test(plain) || /[äöüßÄÖÜ„“…]/.test(plain) || /(^|[\s(-])\p{Lu}\p{Ll}|WLAN/u.test(plain) || /\p{L}{2,} \p{L}{2,}/u.test(plain);
}

test('every text has an English one', () => {
  const known = new Set([...texts.keys(), ...[...texts.values()].flatMap(v => Object.keys(inner(v))), ...[...overrides.values()].flatMap(m => [...m.keys()])]);
  // Single words such as 'an' or 'gesperrt' look like code. They count as text
  // when the catalogue knows the word as German.
  const english = new Set([...texts].flatMap(([k, v]) => words(v === null ? k : text(v))));
  const german = new Set([...texts].filter(([k, v]) => v !== null && k !== 'de-DE').flatMap(([k]) => words(k)).filter(w => !english.has(w)));
  const code = new Set(['admin', 'de', 'null', 'wlan']);
  const missing = used.filter(m => !known.has(m.key) && (isText(m)
    || (!/^[a-z0-9]+([_.-][a-z0-9]*)+$/.test(m.key) && !code.has(m.key) && words(m.key).some(w => german.has(w)))));
  assert.deepEqual(missing.map(m => `${m.file}:${m.line} ${JSON.stringify(m.key)}`), [], 'add these to i18n/en/<area>.json');
});

test('the catalogue fits the source', () => {
  const keys = new Set(used.map(m => m.key));
  assert.deepEqual([...texts.keys()].filter(k => !keys.has(k)), [], 'no longer in the source: remove');
  for (const [file, entries] of overrides) {
    const own = new Set(used.filter(m => m.file === file).map(m => m.key));
    for (const key of entries.keys()) assert.ok(own.has(key), `_overrides.json: ${file} has no ${JSON.stringify(key)}`);
  }
  for (const [key, value] of texts) {
    if (value === null) continue;
    const names = new Set(key.match(/\{\w+\}/g));
    for (const p of text(value).match(/\{\w+\}/g) ?? []) assert.ok(names.has(p), `${JSON.stringify(key)}: ${p} is not in the German text`);
    if (Object.keys(inner(value)).length) assert.ok(names.size, `${JSON.stringify(key)}: "in" without a placeholder`);
  }
});

test('English texts are English', () => {
  const german = /[äöüßÄÖÜ„]|(^|[^\p{L}])(der|das|und|nicht|ist|keine?|wird|werden|auf|mit|für|oder|noch)(?![\p{L}])/iu;
  const all = [...texts].flatMap(([k, v]) => [[k, v === null ? k : text(v)], ...Object.entries(inner(v))]);
  assert.deepEqual(all.filter(([, en]) => german.test(en.replace(/\{\w+\}/g, ''))), []);
  for (const [k, en] of all) assert.equal(/^\s*/.exec(en)[0] + '|' + /\s*$/.exec(en)[0], /^\s*/.exec(k)[0] + '|' + /\s*$/.exec(k)[0], `spaces around ${JSON.stringify(k)}`);
});

const catalogue = (entries, own = {}) => ({ texts: new Map(Object.entries(entries)), overrides: new Map(Object.entries(own).map(([f, e]) => [f, new Map(Object.entries(e))])) });
const swap = (code, entries, own) => translate(`${ROOT}/src/x.tsx`, code, catalogue(entries, own));

test('strings, templates and JSX are swapped', () => {
  assert.equal(swap("const a = 'Ja';", { Ja: 'Yes' }), 'const a = "Yes";');
  assert.equal(swap("const a = 'Ja';", { Ja: null }), "const a = 'Ja';");
  assert.equal(swap('const a = `${x} von ${y}`;', { '{0} von {1}': '{1}: {0}' }), 'const a = `${y}: ${x}`;');
  assert.equal(swap("const a = `${n} Gerät${n === 1 ? '' : 'e'}`;", { '{0} Gerät{1}': { text: '{0} device{1}', in: { e: 's' } } }), 'const a = `${n} device${n === 1 ? \'\' : "s"}`;');
  assert.equal(swap('const a = <p title="Ja">\n  Heute <b>{n}</b>\n  da\n</p>;', { Ja: 'Yes', 'Heute {0}da': 'Here {0} today' }), 'const a = <p title={"Yes"}>{"Here "}<b>{n}</b>{" today"}</p>;');
});

test('code stays as it is', () => {
  const code = "import a from 'Ja';\ntype T = 'Ja';\nconst o = { Ja: 1, 'Ja': 2, de: 'Ja', en: 'Ja' };\nconsole.warn('Ja');\nconst e = <i className=\"Ja\" data-x=\"Ja\" />;\n";
  assert.equal(swap(code, { Ja: 'Yes' }), code);
  assert.equal(swap("const a = 'an';", { an: 'on' }, { 'src/x.tsx': { an: 'at' } }), 'const a = "at";', 'a file can have its own word');
});

test('the English source passes the type check', () => {
  // Finds a word that is also a code word: its English text no longer fits the type.
  const plugin = englishTexts();
  const config = ts.parseJsonConfigFileContent(ts.readConfigFile(`${ROOT}/tsconfig.json`, ts.sys.readFile).config, ts.sys, ROOT);
  const host = ts.createCompilerHost(config.options);
  const read = host.readFile;
  host.readFile = file => plugin.transform(read(file) ?? '', file)?.code ?? read(file);
  const found = ts.getPreEmitDiagnostics(ts.createProgram(config.fileNames, config.options, host));
  assert.deepEqual(found.map(d => `${d.file && srcPath(d.file.fileName)}: ${ts.flattenDiagnosticMessageText(d.messageText, '\n')}`), []);
});

test('explanations are found behind the English labels too', async () => {
  const load = async plugins => {
    const { outputFiles } = await build({ entryPoints: [`${ROOT}/src/glossary/terms.ts`], bundle: true, write: false, format: 'esm', plugins });
    return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].text).toString('base64')}`);
  };
  const plugin = englishTexts();
  const german = await load([]);
  const english = await load([{ name: 'en', setup: b => b.onLoad({ filter: /\.ts$/ }, a => ({ contents: plugin.transform(ts.sys.readFile(a.path), a.path).code, loader: 'ts' })) }]);
  for (const id of german.sortedTerms('de')) {
    for (const label of german.termLabels(id)) {
      const value = texts.get(label);
      assert.equal(english.termForLabel(value === null || value === undefined ? label : text(value)), id, label);
    }
  }
});
