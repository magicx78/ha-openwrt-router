import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { owlBrandModules } from './vite.config';

const src = (file: string): string => fileURLToPath(new URL(`src/cards/${file}`, import.meta.url));

// The dashboard cards are a bundle of their own: Home Assistant loads it on
// every page (add_extra_js_url), so it stays small and free of React.
export default defineConfig({
  plugins: [owlBrandModules()],
  base: './',
  resolve: { alias: { react: src('reactStub.ts') } },
  build: {
    outDir: '../dist',
    emptyOutDir: false, // topology-bundle.js lives there too
    modulePreload: false,
    rollupOptions: {
      input: src('index.ts'),
      output: { entryFileNames: 'router-cards.js' },
    },
  },
});
