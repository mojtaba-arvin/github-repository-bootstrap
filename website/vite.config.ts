import { defineConfig } from 'vite'
import { tanstackStart } from '@tanstack/react-start/plugin/vite'
import viteReact from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const config = defineConfig({
  base: process.env.GITHUB_ACTIONS === 'true' ? '/github-repository-bootstrap/' : '/',
  resolve: { tsconfigPaths: true },
  // gifenc's CommonJS entry needs its ESM build bundled for the browser.
  ssr: { noExternal: ['gifenc'] },
  plugins: [
    tailwindcss(),
    tanstackStart({
      prerender: {
        enabled: true,
        crawlLinks: true,
        failOnError: true,
      },
    }),
    viteReact(),
  ],
})

export default config
