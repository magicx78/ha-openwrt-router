/// <reference types="vite/client" />

// Allow importing CSS files with ?inline query as a string
declare module '*.css?inline' {
  const content: string;
  export default content;
}

// The brand's tokens (scoped) and @font-face rules (vite.config.ts, owlBrandModules)
declare module 'virtual:owl-tokens' {
  const content: string;
  export default content;
}
declare module 'virtual:owl-font-faces' {
  const content: string;
  export default content;
}
