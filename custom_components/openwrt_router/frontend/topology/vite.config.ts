import { readFile } from 'node:fs/promises';
import { dirname, join, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import { englishTexts } from './i18n/transform.mjs';
import { fontFacesModuleSource, tokensModuleSource } from './src/brand/scopeTokens';

// The IoT OWL brand files (fonts, tokens) live in ../owl-brand, outside the
// Vite root. In production the integration serves them next to the bundle;
// the dev server serves them under /owl-brand/ (dev only, read-only).
const BRAND_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'owl-brand');
const owlBrandDev = (): Plugin => ({
  name: 'owl-brand-dev',
  apply: 'serve',
  configureServer(server) {
    server.middlewares.use('/owl-brand/', (req, res, next) => {
      let rel: string;
      try {
        rel = decodeURIComponent((req.url ?? '').split('?')[0]);
      } catch {
        return next(); // malformed escape such as "%E0%A4%A"
      }
      const path = normalize(join(BRAND_DIR, rel));
      if (!path.startsWith(BRAND_DIR + sep) || !path.endsWith('.woff2')) return next();
      readFile(path).then(
        body => { res.setHeader('Content-Type', 'font/woff2'); res.end(body); },
        () => next(),
      );
    });
  },
});

// Two virtual modules from the unchanged brand copy (src/brand/scopeTokens.ts):
// "virtual:owl-tokens": owl-tokens.css without comments, its :root block moved
//   to .owl-scope at build time; a token file without :root fails the build.
// "virtual:owl-font-faces": fonts.css without comments (its header names the
//   Google Fonts address it was fetched from; no use in the bundle), url(./…)
//   untouched (Vite's ?inline would rewrite them and emit or inline fonts).
const VIRTUAL = {
  'virtual:owl-tokens': async () => tokensModuleSource(await readFile(join(BRAND_DIR, 'tokens', 'owl-tokens.css'), 'utf8')),
  'virtual:owl-font-faces': async () => fontFacesModuleSource(await readFile(join(BRAND_DIR, 'fonts', 'fonts.css'), 'utf8')),
} as const;
export const owlBrandModules = (): Plugin => ({
  name: 'owl-brand-modules',
  resolveId(id) {
    return id in VIRTUAL ? '\0' + id : null;
  },
  load(id) {
    const key = id.startsWith('\0') ? id.slice(1) : '';
    return key in VIRTUAL ? VIRTUAL[key as keyof typeof VIRTUAL]() : null;
  },
});

// `--mode en` builds (or serves) the panel in English: docs/panel-language.md.
export default defineConfig(({ mode }) => ({
  plugins: [mode === 'en' && englishTexts(), react(), owlBrandDev(), owlBrandModules()],
  base: './',
  build: {
    outDir: '../dist',
    rollupOptions: {
      output: {
        entryFileNames: mode === 'en' ? 'topology-bundle.en.js' : 'topology-bundle.js',
        chunkFileNames: '[name].js',
        assetFileNames: '[name][extname]',
      },
    },
  },
}));
