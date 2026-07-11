import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const rootDir = path.resolve(__dirname, '..')
  // Load the shared root .env with no prefix filter so the dev proxy can read
  // API_PORT (the backend reads the same value), keeping both sides in sync
  // when the default port 8000 is taken by another project.
  const env = loadEnv(mode, rootDir, '')
  const apiPort = env.API_PORT || '8000'

  return {
    // Read .env from the repo root: backend and frontend share one .env file.
    envDir: rootDir,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': path.resolve(__dirname, './src') },
    },
    server: {
      port: 5173,
      // Same-origin in dev: proxy /api to the FastAPI backend (no CORS needed).
      proxy: {
        '/api': { target: `http://127.0.0.1:${apiPort}`, changeOrigin: true },
      },
    },
  }
})
