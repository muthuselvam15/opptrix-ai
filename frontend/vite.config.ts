import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'OPPTRIX AI',
        short_name: 'OPPTRIX',
        description: 'Discover Opportunities. Create Advantages.',
        theme_color: '#CBCBCB',
        background_color: '#CBCBCB',
        display: 'standalone',
        icons: [{ src: 'icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
      },
      workbox: { navigateFallbackDenylist: [/^\/api/] },
    }),
  ],
  server: { port: 5173, strictPort: true },
})
