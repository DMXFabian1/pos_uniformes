import fs from 'fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import basicSsl from '@vitejs/plugin-basic-ssl'
import { VitePWA } from 'vite-plugin-pwa'

// La API corre en la PC principal (FastAPI, puerto 8000). En desarrollo, Vite
// hace de proxy para /api y /health, asi el iPhone solo habla con :5173.
const API_TARGET = process.env.VITE_API_URL || 'http://localhost:8000'

// HTTPS es obligatorio para que el iPhone deje usar la camara.
// Si existen certificados propios en .certs/ (p. ej. generados con mkcert y ya
// confiados en el iPhone) se usan; si no, se genera uno autofirmado al vuelo.
// Leerlos aqui de forma condicional evita que `vite build` truene sin .certs/.
const CERT_DIR = '.certs'
const hasOwnCerts =
  fs.existsSync(`${CERT_DIR}/key.pem`) && fs.existsSync(`${CERT_DIR}/cert.pem`)

const pwaManifest = {
  name: 'POS Uniformes — Vendedora',
  short_name: 'Uniformes',
  description: 'Herramienta de trabajo para vendedoras de uniformes',
  theme_color: '#8a4326',
  background_color: '#fdfaf4',
  display: 'standalone',
  orientation: 'portrait',
  start_url: '/',
  icons: [
    { src: 'icons/icon-192.png', sizes: '192x192', type: 'image/png' },
    { src: 'icons/icon-512.png', sizes: '512x512', type: 'image/png' },
  ],
}

export default defineConfig({
  plugins: [
    react(),
    !hasOwnCerts && basicSsl(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icons/*.png'],
      manifest: pwaManifest,
      workbox: {
        globPatterns: ['**/*.{js,css,html,ico,png,svg,wasm}'],
        runtimeCaching: [
          {
            // El catalogo cambia poco: se sirve del cache y se refresca detras.
            urlPattern: /\/api\/v1\/catalog/,
            handler: 'StaleWhileRevalidate',
            options: {
              cacheName: 'catalog-cache',
              expiration: { maxAgeSeconds: 60 * 60 * 4 },
            },
          },
        ],
      },
    }),
  ].filter(Boolean),
  server: {
    host: true,
    https: hasOwnCerts
      ? {
          key: fs.readFileSync(`${CERT_DIR}/key.pem`),
          cert: fs.readFileSync(`${CERT_DIR}/cert.pem`),
        }
      : true,
    proxy: {
      '/api':    { target: API_TARGET, changeOrigin: true },
      '/health': { target: API_TARGET, changeOrigin: true },
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.js'],
  },
})
