import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // The end-to-end tests (playwright.config.ts) run their own backend on another port.
      '/api': process.env.BOOKFORGE_API_PROXY ?? 'http://127.0.0.1:8000',
    },
  },
})
