import { Agent } from 'node:http'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The end-to-end tests (playwright.config.ts) run their own backend on another port. They send so many
// requests that Windows runs out of local ports if each one opens a connection, which is what the proxy
// does by default (#578). Their backend keeps idle connections open for long (e2e/backend.mjs):
// otherwise it could close one just as the proxy sends a request on it.
const testBackend = process.env.BOOKFORGE_API_PROXY

export default defineConfig({
  plugins: [react()],
  // Unset, Vite's default folder applies. Each end-to-end dev server gets its own, so that two
  // running at once never write the same dependency cache.
  cacheDir: process.env.BOOKFORGE_VITE_CACHE || undefined,
  server: {
    port: 5173,
    proxy: {
      '/api': testBackend
        ? { target: testBackend, changeOrigin: true, agent: new Agent({ keepAlive: true }) }
        : 'http://127.0.0.1:8000',
    },
  },
})
