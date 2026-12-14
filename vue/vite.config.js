import { fileURLToPath, URL } from 'node:url'
const path = require('path')
require('dotenv').config() // loads from /vue/.env

const VUE_PORT = process.env.VUE_PORT || 3000
const BACKEND_PORT = process.env.BACKEND_PORT || 8080

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://router.vuejs.org/guide/essentials/navigation.html
// https://vueschool.io/lessons/the-scaffolded-codebase-vite-only

// https://vitejs.dev/config/
export default defineConfig({
  server: {
    port: VUE_PORT,
    proxy: {
      watch: {
        usePolling: true,
      },
      '/api/': {
        target: 'http://localhost:' + BACKEND_PORT + '/',
        changeOrigin: true
      },
      // Keycloak login + callback are served by Flask. Keep the original Host so
      // the redirect_uri points back to the Vite dev server (same origin as the SPA).
      '^/(login|auth)(\\?.*)?$': {
        target: 'http://localhost:' + BACKEND_PORT + '/',
        changeOrigin: false
      }
    }
  },
  plugins: [
    vue(),
  ],
  define: {
    APP_VERSION: JSON.stringify(process.env.npm_package_version),
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  }
})