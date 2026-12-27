import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { englishTexts } from './i18n/transform.mjs';
import { owlBrandModules } from './vite.config';

const src = (file: string): string => fileURLToPath(new URL(`src/cards/${file}`, import.meta.url));

// The dashboard cards are a bundle of their own: Home Assistant loads it on
// every page (add_extra_js_url), so it stays small and free of React.
export default defineConfig(({ mode }) => ({
  plugins: [mode === 'en' && englishTexts(), owlBrandModules()],
  base: './',
  resolve: { alias: { react: src('reactStub.ts') } },
  build: {
    outDir: '../dist',
    emptyOutDir: false, // topology-bundle.js lives there too
    modulePreload: false,
    rollupOptions: {
      input: src('index.ts'),
      output: { entryFileNames: mode === 'en' ? 'router-cards.en.js' : 'router-cards.js' },
    },
  },
}));
