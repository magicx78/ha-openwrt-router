import { readFile } from 'node:fs/promises';
import { dirname, join, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

// The IoT OWL brand files (fonts, tokens) live in ../owl-brand, outside the
// Vite root. In production the integration serves them next to the bundle;
// the dev server serves them under /owl-brand/ (dev only, read-only).
const BRAND_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'owl-brand');
const owlBrandDev = (): Plugin => ({
  name: 'owl-brand-dev',
  apply: 'serve',
  configureServer(server) {
    server.middlewares.use('/owl-brand/', (req, res, next) => {
      const path = normalize(join(BRAND_DIR, decodeURIComponent((req.url ?? '').split('?')[0])));
      if (!path.startsWith(BRAND_DIR + sep) || !path.endsWith('.woff2')) return next();
      readFile(path).then(
        body => { res.setHeader('Content-Type', 'font/woff2'); res.end(body); },
        () => next(),
      );
    });
  },
});

export default defineConfig({
  plugins: [react(), owlBrandDev()],
  base: './',
  build: {
    outDir: '../dist',
    rollupOptions: {
      output: {
        entryFileNames: 'topology-bundle.js',
        chunkFileNames: '[name].js',
        assetFileNames: '[name][extname]',
      },
    },
  },
});
