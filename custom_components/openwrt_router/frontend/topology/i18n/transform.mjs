/**
 * transform.mjs — the English build of the panel and the dashboard cards.
 *
 * The source keeps its German texts. For the English bundle this module swaps
 * every text for its English one from i18n/en/*.json while Vite builds, so the
 * German bundle contains no trace of it and needs no lookup at run time.
 *
 * A text ("message") is a string literal, a template literal or the text of a
 * JSX element. Values inside it are numbered: `${n} von ${m}` and
 * <p>{n} von {m}</p> both have the key "{0} von {1}". The English text may put
 * the numbers in another order or leave one out.
 *
 * Rules and how-to: docs/panel-language.md. Guard: i18n/i18n.test.mjs.
 */

import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const EN_DIR = join(ROOT, 'i18n', 'en');
const K = ts.SyntaxKind;

// ── Catalogue ───────────────────────────────────────────────────────────────

/** All catalogue files as one map. The same German text twice is an error. */
export function loadCatalogue() {
  const texts = new Map();
  const overrides = new Map();
  for (const file of readdirSync(EN_DIR).filter(f => f.endsWith('.json')).sort()) {
    const content = JSON.parse(readFileSync(join(EN_DIR, file), 'utf8'));
    if (file === '_overrides.json') {
      for (const [path, entries] of Object.entries(content)) overrides.set(path, new Map(Object.entries(entries)));
      continue;
    }
    for (const [key, value] of Object.entries(content)) {
      if (texts.has(key)) throw new Error(`i18n/en/${file}: "${key}" is already in another file`);
      texts.set(key, value);
    }
  }
  return { texts, overrides };
}

export const srcPath = file => relative(ROOT, file).split(sep).join('/');

// ── Messages of a source file ───────────────────────────────────────────────

const parse = (file, code) =>
  ts.createSourceFile(file, code, ts.ScriptTarget.Latest, true, file.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);

/** JSX text as React shows it: line breaks with their indentation vanish. */
function jsxText(raw) {
  const lines = raw.split(/\r\n|\n|\r/);
  const last = lines.reduce((n, l, i) => (/[^ \t]/.test(l) ? i : n), 0);
  let out = '';
  lines.forEach((line, i) => {
    let t = line.replace(/\t/g, ' ');
    if (i > 0) t = t.replace(/^ +/, '');
    if (i < lines.length - 1) t = t.replace(/ +$/, '');
    if (t) out += i === last ? t : `${t} `;
  });
  return decode(out);
}

const ENTITIES = { nbsp: '\u00a0', amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", middot: '·', rarr: '→', larr: '←', hellip: '…', times: '×', ndash: '–', mdash: '—' };
function decode(text) {
  return text.replace(/&(#x?[0-9a-f]+|\w+);/gi, (whole, name) => {
    if (name[0] === '#') return String.fromCodePoint(name[1].toLowerCase() === 'x' ? parseInt(name.slice(2), 16) : Number(name.slice(1)));
    if (name in ENTITIES) return ENTITIES[name];
    throw new Error(`unknown entity ${whole}`);
  });
}

/** Places where a string is never a text for people. */
function isCode(node) {
  const p = node.parent;
  if (ts.isImportDeclaration(p) || ts.isExportDeclaration(p) || ts.isExternalModuleReference(p) || ts.isLiteralTypeNode(p)) return true;
  if ((ts.isPropertyAssignment(p) || ts.isPropertySignature(p) || ts.isMethodDeclaration(p)) && p.name === node) return true;
  return false;
}

/** Attributes and properties that never carry a text for people. */
const CODE_NAMES = new Set(['class', 'className', 'key', 'id', 'd', 'viewBox', 'style', 'type', 'role', 'rel', 'target', 'href', 'points', 'transform', 'stroke', 'fill', 'fontFamily', 'aria-labelledby', 'aria-describedby', 'aria-controls', 'documentationURL']);

/** A whole branch without texts to translate. */
function isCodeBranch(node) {
  if (ts.isTypeNode(node) && !ts.isExpressionWithTypeArguments(node)) return true;
  if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression) && node.expression.expression.getText() === 'console') return true;
  if (!ts.isJsxAttribute(node) && !ts.isPropertyAssignment(node)) return false;
  const name = ts.isStringLiteral(node.name) ? node.name.text : node.name.getText();
  if (CODE_NAMES.has(name) || name.startsWith('data-')) return true;
  // {de: …, en: …}: written in both languages in the source itself.
  const has = other => ts.isObjectLiteralExpression(node.parent) && node.parent.properties.some(p => p.name?.getText() === other);
  return (name === 'de' && has('en')) || (name === 'en' && has('de'));
}

/** Invented data of the development page: stays as it is. */
export const isMock = file => /mock(data)?\.ts$/i.test(file);

/** Something to read: a letter, German quotation marks around a value, or a date such as {0}.{1}.{2} */
const hasLetter = text => /[\p{L}„]/u.test(text.replace(/\{\d+\}/g, '')) || /\{\d+\}\.\{\d+\}\./.test(text);

/**
 * Every message of a file: {kind, key, node, parts}. `parts` are the
 * placeholders in order. Nested messages (inside a placeholder) come as well.
 */
export function messagesOf(sf) {
  const found = [];
  const visit = node => {
    if (isCodeBranch(node)) return;
    if ((ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) && !isCode(node)) {
      if (!ts.isTaggedTemplateExpression(node.parent)) found.push({ kind: 'string', key: ts.isJsxAttribute(node.parent) ? decode(node.text) : node.text, node, parts: [] });
    } else if (ts.isTemplateExpression(node) && !ts.isTaggedTemplateExpression(node.parent)) {
      let key = node.head.text;
      node.templateSpans.forEach((s, i) => { key += `{${i}}${s.literal.text}`; });
      found.push({ kind: 'template', key, node, parts: node.templateSpans.map(s => s.expression) });
    } else if (ts.isJsxElement(node) || ts.isJsxFragment(node)) {
      const parts = [];
      let key = '';
      let text = false;
      for (const child of node.children) {
        if (ts.isJsxText(child)) {
          const t = jsxText(child.text);
          key += t;
          text ||= hasLetter(t);
        } else if (ts.isJsxExpression(child) && child.expression && ts.isStringLiteral(child.expression)) {
          key += child.expression.text; // {' '}
          text ||= hasLetter(child.expression.text);
        } else if (!(ts.isJsxExpression(child) && !child.expression)) {
          key += `{${parts.length}}`;
          parts.push(child);
        }
      }
      if (text) {
        found.push({ kind: 'jsx', key, node, parts });
        ts.forEachChild(node.openingElement ?? node.openingFragment, visit);
        parts.forEach(visit);
        return;
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return found.filter(m => hasLetter(m.key));
}

export const messagesOfFile = (file, code = readFileSync(file, 'utf8')) => messagesOf(parse(file, code));

// ── Build ───────────────────────────────────────────────────────────────────

const quote = text => JSON.stringify(text).replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
const inTemplate = text => text.replace(/[\\`]|\$\{/g, m => `\\${m}`).replace(/\r/g, '\\r');
/** "{0} von {1}" → ['', 0, ' von ', 1, ''] */
const split = text => text.split(/\{(\d+)\}/).map((t, i) => (i % 2 ? Number(t) : t));

/**
 * The file with English texts. A value of the catalogue is the English text,
 * null (same in English), or {text, in}: `in` holds the words inside the
 * placeholders of this one message (the "e" of `Gerät${n === 1 ? '' : 'e'}`).
 */
export function translate(file, code, { texts, overrides }) {
  const sf = parse(file, code);
  const own = overrides.get(srcPath(file));
  const byNode = new Map(messagesOf(sf).map(m => [m.node, m]));

  const print = (node, scopes) => {
    const m = byNode.get(node);
    let inner = scopes;
    let english;
    if (m) {
      for (const s of [...scopes, own]) if (english === undefined && s?.has(m.key)) english = s.get(m.key);
      if (english === undefined) english = texts.get(m.key);
      if (english && typeof english === 'object') {
        inner = [new Map(Object.entries(english.in)), ...scopes];
        english = english.text;
      }
    }
    if (typeof english !== 'string') return copy(node, inner);
    if (m.kind === 'string') {
      const text = quote(english);
      return ts.isJsxAttribute(node.parent) ? `{${text}}` : text;
    }
    if (m.kind === 'template') {
      return `\`${split(english).map(p => (typeof p === 'number' ? `\${${print(m.parts[p], inner)}}` : inTemplate(p))).join('')}\``;
    }
    const open = node.openingElement ?? node.openingFragment;
    const close = node.closingElement ?? node.closingFragment;
    const body = split(english).map(p => (typeof p === 'number' ? print(m.parts[p], inner) : p && `{${quote(p)}}`)).join('');
    return print(open, scopes) + body + code.slice(close.getStart(sf), close.end);
  };

  /** The source text of a node with its children printed anew. */
  const copy = (node, scopes) => {
    let out = '';
    let pos = node.getStart(sf);
    ts.forEachChild(node, child => {
      const start = child.getStart(sf);
      if (start < pos) return;
      out += code.slice(pos, start) + print(child, scopes);
      pos = child.end;
    });
    return out + code.slice(pos, node.end);
  };

  return code.slice(0, sf.getStart(sf)) + copy(sf, []);
}

/** Vite plugin: English texts for everything below src/. */
export function englishTexts() {
  const catalogue = loadCatalogue();
  return {
    name: 'english-texts',
    enforce: 'pre',
    transform(code, id) {
      const file = id.split('?')[0];
      if (id.includes('?') || !/\.tsx?$/.test(file) || isMock(file) || !file.startsWith(join(ROOT, 'src') + sep)) return null;
      return { code: translate(file, code, catalogue), map: null };
    },
  };
}
