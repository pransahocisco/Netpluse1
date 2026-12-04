import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/devices': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
      '/analytics': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
})
