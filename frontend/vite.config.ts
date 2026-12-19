import tailwind from '@tailwindcss/vite'
import { defineConfig } from 'vite'
import { createApi } from './api'
export default defineConfig({
  server: { cors: false },
  preview: { cors: false },
  plugins: [
    tailwind(),
    {
      name: 'blinkbridge-api',
      configureServer(server) {
        server.middlewares.use(createApi())
      },
      configurePreviewServer(server) {
        server.middlewares.use(createApi())
      },
    },
  ],
})
